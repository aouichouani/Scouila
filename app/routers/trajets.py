import sqlite3
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.concurrency import run_in_threadpool

from ..database import get_db, lister, obtenir
from ..schemas import EvenementCree, Position, TrajetCree
from ..security import exiger_admin
from ..services.notifications import get_service_notifications
from ..services.tracking import hub

router = APIRouter(prefix="/api/trajets", tags=["Trajets et suivi temps réel"])


def _maintenant() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _charger_trajet_complet(conn: sqlite3.Connection, trajet_id: int) -> dict:
    return obtenir(
        conn,
        """SELECT t.*, l.nom AS ligne_nom, b.immatriculation AS bus_immatriculation,
                  c.nom AS chauffeur_nom, c.prenom AS chauffeur_prenom, c.telephone AS chauffeur_telephone
           FROM trajets t
           JOIN lignes l ON l.id = t.ligne_id
           JOIN bus b ON b.id = t.bus_id
           JOIN chauffeurs c ON c.id = t.chauffeur_id
           WHERE t.id = ?""",
        (trajet_id,),
        "Trajet introuvable",
    )


def _changer_statut(conn: sqlite3.Connection, trajet_id: int, statut: str) -> dict:
    trajet = obtenir(conn, "SELECT * FROM trajets WHERE id = ?", (trajet_id,), "Trajet introuvable")
    if statut == "en_cours":
        if trajet["statut"] not in ("planifie",):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Transition impossible depuis '{trajet['statut']}'")
        conn.execute("UPDATE trajets SET statut = 'en_cours', heure_debut = ? WHERE id = ?", (_maintenant(), trajet_id))
    elif statut == "termine":
        if trajet["statut"] != "en_cours":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Seul un trajet en cours peut être terminé")
        conn.execute("UPDATE trajets SET statut = 'termine', heure_fin = ? WHERE id = ?", (_maintenant(), trajet_id))
    elif statut == "annule":
        if trajet["statut"] in ("termine", "annule"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Transition impossible depuis '{trajet['statut']}'")
        conn.execute("UPDATE trajets SET statut = 'annule' WHERE id = ?", (trajet_id,))
    conn.commit()
    return _charger_trajet_complet(conn, trajet_id)


def _message_evenement(eleve: dict, trajet: dict, type_evt: str, arret_nom: str | None) -> str:
    enfant = f"{eleve['prenom']} {eleve['nom']}"
    bus = trajet.get("bus_immatriculation", "")
    ligne = trajet.get("ligne_nom", "")
    heure = _maintenant()
    if type_evt == "embarque":
        return (f"Bonjour, votre enfant {enfant} a été pris(e) en charge à {heure} "
                f"par le bus {bus} (ligne {ligne}). Transport scolaire.")
    if type_evt == "depose":
        cible = f"à l'arrêt {arret_nom}" if arret_nom else "à destination"
        return (f"Bonjour, votre enfant {enfant} a été déposé(e) {cible} à {heure} "
                f"(bus {bus}, ligne {ligne}). Transport scolaire.")
    return (f"Bonjour, votre enfant {enfant} était absent(e) du trajet du bus {bus} "
            f"(ligne {ligne}) à {heure}. Transport scolaire.")


@router.get("")
def lister_trajets(
    date: str | None = None,
    statut: str | None = None,
    type: str | None = None,
    ligne_id: int | None = None,
    bus_id: int | None = None,
    chauffeur_id: int | None = None,
    limite: int = Query(default=100, ge=1, le=500),
    decalage: int = Query(default=0, ge=0),
    db: sqlite3.Connection = Depends(get_db),
    admin: dict = Depends(exiger_admin),
):
    sql = """SELECT t.*, l.nom AS ligne_nom, b.immatriculation AS bus_immatriculation,
                    c.nom AS chauffeur_nom, c.prenom AS chauffeur_prenom
             FROM trajets t
             JOIN lignes l ON l.id = t.ligne_id
             JOIN bus b ON b.id = t.bus_id
             JOIN chauffeurs c ON c.id = t.chauffeur_id
             WHERE 1=1"""
    params: list = []
    if date:
        sql += " AND t.date = ?"
        params.append(date)
    if statut:
        sql += " AND t.statut = ?"
        params.append(statut)
    if type:
        sql += " AND t.type = ?"
        params.append(type)
    if ligne_id is not None:
        sql += " AND t.ligne_id = ?"
        params.append(ligne_id)
    if bus_id is not None:
        sql += " AND t.bus_id = ?"
        params.append(bus_id)
    if chauffeur_id is not None:
        sql += " AND t.chauffeur_id = ?"
        params.append(chauffeur_id)
    sql += " ORDER BY t.date DESC, t.id DESC LIMIT ? OFFSET ?"
    params += [limite, decalage]
    return lister(db, sql, tuple(params))


@router.get("/en-cours")
def trajets_en_cours(db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    trajets = lister(
        db,
        """SELECT t.*, l.nom AS ligne_nom, b.immatriculation AS bus_immatriculation,
                  c.nom AS chauffeur_nom, c.prenom AS chauffeur_prenom
           FROM trajets t
           JOIN lignes l ON l.id = t.ligne_id
           JOIN bus b ON b.id = t.bus_id
           JOIN chauffeurs c ON c.id = t.chauffeur_id
           WHERE t.statut = 'en_cours' ORDER BY t.id""",
    )
    for t in trajets:
        pos = db.execute(
            "SELECT * FROM positions_bus WHERE trajet_id = ? ORDER BY id DESC LIMIT 1", (t["id"],)
        ).fetchone()
        t["position_actuelle"] = dict(pos) if pos else None
    return trajets


@router.post("", status_code=201)
def creer_trajet(donnees: TrajetCree, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    ligne = obtenir(db, "SELECT * FROM lignes WHERE id = ? AND actif = 1", (donnees.ligne_id,), "Ligne introuvable ou désactivée")
    obtenir(db, "SELECT id FROM bus WHERE id = ? AND actif = 1", (donnees.bus_id,), "Bus introuvable ou désactivé")
    obtenir(db, "SELECT id FROM chauffeurs WHERE id = ? AND actif = 1", (donnees.chauffeur_id,), "Chauffeur introuvable ou désactivé")
    if donnees.type != ligne["type"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Le type du trajet ({donnees.type}) doit correspondre à celui de la ligne ({ligne['type']})",
        )
    cur = db.execute(
        """INSERT INTO trajets (ligne_id, bus_id, chauffeur_id, date, heure_prevue, type)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (donnees.ligne_id, donnees.bus_id, donnees.chauffeur_id, donnees.date, donnees.heure_prevue, donnees.type),
    )
    db.commit()
    return _charger_trajet_complet(db, cur.lastrowid)


@router.get("/{trajet_id}")
def obtenir_trajet(trajet_id: int, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    return _charger_trajet_complet(db, trajet_id)


@router.post("/{trajet_id}/demarrer")
async def demarrer_trajet(trajet_id: int, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    trajet = _changer_statut(db, trajet_id, "en_cours")
    await hub.publier("trajet", {"action": "demarre", "trajet": trajet})
    return trajet


@router.post("/{trajet_id}/terminer")
async def terminer_trajet(trajet_id: int, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    trajet = _changer_statut(db, trajet_id, "termine")
    await hub.publier("trajet", {"action": "termine", "trajet": trajet})
    return trajet


@router.post("/{trajet_id}/annuler")
async def annuler_trajet(trajet_id: int, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    trajet = _changer_statut(db, trajet_id, "annule")
    await hub.publier("trajet", {"action": "annule", "trajet": trajet})
    return trajet


@router.post("/{trajet_id}/position", status_code=201)
async def ajouter_position(
    trajet_id: int,
    position: Position,
    db: sqlite3.Connection = Depends(get_db),
    admin: dict = Depends(exiger_admin),
):
    trajet = obtenir(db, "SELECT * FROM trajets WHERE id = ?", (trajet_id,), "Trajet introuvable")
    if trajet["statut"] != "en_cours":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Le trajet doit être en cours pour envoyer une position")
    cur = db.execute(
        "INSERT INTO positions_bus (trajet_id, latitude, longitude, vitesse) VALUES (?, ?, ?, ?)",
        (trajet_id, position.latitude, position.longitude, position.vitesse),
    )
    db.commit()
    pos = obtenir(db, "SELECT * FROM positions_bus WHERE id = ?", (cur.lastrowid,))
    await hub.publier("position", {"trajet_id": trajet_id, "position": pos})
    return pos


@router.get("/{trajet_id}/position-actuelle")
def position_actuelle(trajet_id: int, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    obtenir(db, "SELECT id FROM trajets WHERE id = ?", (trajet_id,), "Trajet introuvable")
    pos = db.execute(
        "SELECT * FROM positions_bus WHERE trajet_id = ? ORDER BY id DESC LIMIT 1", (trajet_id,)
    ).fetchone()
    if pos is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Aucune position enregistrée pour ce trajet")
    return dict(pos)


@router.get("/{trajet_id}/positions")
def historique_positions(
    trajet_id: int,
    limite: int = Query(default=500, ge=1, le=5000),
    db: sqlite3.Connection = Depends(get_db),
    admin: dict = Depends(exiger_admin),
):
    obtenir(db, "SELECT id FROM trajets WHERE id = ?", (trajet_id,), "Trajet introuvable")
    return lister(
        db,
        "SELECT * FROM positions_bus WHERE trajet_id = ? ORDER BY id DESC LIMIT ?",
        (trajet_id, limite),
    )


@router.post("/{trajet_id}/evenements", status_code=201)
async def ajouter_evenement(
    trajet_id: int,
    evenement: EvenementCree,
    db: sqlite3.Connection = Depends(get_db),
    admin: dict = Depends(exiger_admin),
):
    trajet = obtenir(db, "SELECT * FROM trajets WHERE id = ?", (trajet_id,), "Trajet introuvable")
    if trajet["statut"] != "en_cours":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Le trajet doit être en cours pour enregistrer un événement")
    eleve = obtenir(db, "SELECT * FROM eleves WHERE id = ? AND actif = 1", (evenement.eleve_id,), "Élève introuvable ou désactivé")
    arret_nom = None
    if evenement.arret_id is not None:
        arret = obtenir(db, "SELECT * FROM arrets WHERE id = ?", (evenement.arret_id,), "Arrêt introuvable")
        arret_nom = arret["nom"]
    cur = db.execute(
        """INSERT INTO evenements_transport (trajet_id, eleve_id, type, arret_id, latitude, longitude)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (trajet_id, eleve["id"], evenement.type, evenement.arret_id, evenement.latitude, evenement.longitude),
    )
    db.commit()
    evt = obtenir(db, "SELECT * FROM evenements_transport WHERE id = ?", (cur.lastrowid,))
    trajet_complet = _charger_trajet_complet(db, trajet_id)
    message = _message_evenement(eleve, trajet_complet, evenement.type, arret_nom)
    parent = obtenir(db, "SELECT * FROM parents WHERE id = ?", (eleve["parent_id"],), "Parent introuvable")
    alertes = await run_in_threadpool(
        get_service_notifications().notifier_parent, db, parent, eleve, trajet_complet, evenement.type, message
    )
    evt_complet = {**evt, "eleve_nom": eleve["nom"], "eleve_prenom": eleve["prenom"], "arret_nom": arret_nom}
    await hub.publier("evenement", {"trajet_id": trajet_id, "evenement": evt_complet})
    for alerte in alertes:
        await hub.publier("alerte", alerte)
    return {"evenement": evt_complet, "alertes_envoyees": alertes}


@router.get("/{trajet_id}/evenements")
def lister_evenements(trajet_id: int, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    obtenir(db, "SELECT id FROM trajets WHERE id = ?", (trajet_id,), "Trajet introuvable")
    return lister(
        db,
        """SELECT ev.*, e.nom AS eleve_nom, e.prenom AS eleve_prenom, e.classe AS eleve_classe, a.nom AS arret_nom
           FROM evenements_transport ev
           JOIN eleves e ON e.id = ev.eleve_id
           LEFT JOIN arrets a ON a.id = ev.arret_id
           WHERE ev.trajet_id = ? ORDER BY ev.id""",
        (trajet_id,),
    )


@router.get("/{trajet_id}/suivi")
def suivi_trajet(trajet_id: int, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    trajet = _charger_trajet_complet(db, trajet_id)
    pos = db.execute(
        "SELECT * FROM positions_bus WHERE trajet_id = ? ORDER BY id DESC LIMIT 1", (trajet_id,)
    ).fetchone()
    evenements = lister(db, "SELECT * FROM evenements_transport WHERE trajet_id = ? ORDER BY id", (trajet_id,))
    embarques = sum(1 for e in evenements if e["type"] == "embarque")
    deposes = sum(1 for e in evenements if e["type"] == "depose")
    return {
        "trajet": trajet,
        "position_actuelle": dict(pos) if pos else None,
        "nombre_positions": db.execute(
            "SELECT COUNT(*) FROM positions_bus WHERE trajet_id = ?", (trajet_id,)
        ).fetchone()[0],
        "evenements": evenements,
        "eleves_embarques": embarques,
        "eleves_deposes": deposes,
        "eleves_a_bord": max(0, embarques - deposes),
    }
