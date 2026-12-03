import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..database import get_db, lister, obtenir
from ..schemas import AffectationBus, ChauffeurCree, ChauffeurModifie
from ..security import exiger_admin

router = APIRouter(prefix="/api/chauffeurs", tags=["Chauffeurs"])


@router.get("")
def lister_chauffeurs(
    q: str | None = None,
    actif: bool | None = None,
    limite: int = Query(default=100, ge=1, le=500),
    decalage: int = Query(default=0, ge=0),
    db: sqlite3.Connection = Depends(get_db),
    admin: dict = Depends(exiger_admin),
):
    sql = "SELECT * FROM chauffeurs WHERE 1=1"
    params: list = []
    if actif is not None:
        sql += " AND actif = ?"
        params.append(1 if actif else 0)
    if q:
        sql += " AND (nom LIKE ? OR prenom LIKE ? OR telephone LIKE ? OR numero_permis LIKE ?)"
        like = f"%{q}%"
        params += [like, like, like, like]
    sql += " ORDER BY id LIMIT ? OFFSET ?"
    params += [limite, decalage]
    return lister(db, sql, tuple(params))


@router.post("", status_code=201)
def creer_chauffeur(donnees: ChauffeurCree, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    existe = db.execute("SELECT id FROM chauffeurs WHERE numero_permis = ?", (donnees.numero_permis,)).fetchone()
    if existe:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Ce numéro de permis est déjà enregistré")
    cur = db.execute(
        "INSERT INTO chauffeurs (nom, prenom, telephone, email, numero_permis) VALUES (?, ?, ?, ?, ?)",
        (donnees.nom, donnees.prenom, donnees.telephone, donnees.email, donnees.numero_permis),
    )
    db.commit()
    return obtenir(db, "SELECT * FROM chauffeurs WHERE id = ?", (cur.lastrowid,))


@router.get("/{chauffeur_id}")
def obtenir_chauffeur(chauffeur_id: int, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    return obtenir(db, "SELECT * FROM chauffeurs WHERE id = ?", (chauffeur_id,), "Chauffeur introuvable")


@router.patch("/{chauffeur_id}")
def modifier_chauffeur(
    chauffeur_id: int,
    donnees: ChauffeurModifie,
    db: sqlite3.Connection = Depends(get_db),
    admin: dict = Depends(exiger_admin),
):
    obtenir(db, "SELECT id FROM chauffeurs WHERE id = ?", (chauffeur_id,), "Chauffeur introuvable")
    champs = donnees.model_dump(exclude_unset=True)
    if "numero_permis" in champs and champs["numero_permis"] is not None:
        existe = db.execute(
            "SELECT id FROM chauffeurs WHERE numero_permis = ? AND id != ?",
            (champs["numero_permis"], chauffeur_id),
        ).fetchone()
        if existe:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Ce numéro de permis est déjà enregistré")
    if "actif" in champs and champs["actif"] is not None:
        champs["actif"] = 1 if champs["actif"] else 0
    if champs:
        sql = "UPDATE chauffeurs SET " + ", ".join(f"{c} = ?" for c in champs) + " WHERE id = ?"
        db.execute(sql, (*champs.values(), chauffeur_id))
        db.commit()
    return obtenir(db, "SELECT * FROM chauffeurs WHERE id = ?", (chauffeur_id,))


@router.delete("/{chauffeur_id}")
def desactiver_chauffeur(chauffeur_id: int, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    obtenir(db, "SELECT id FROM chauffeurs WHERE id = ?", (chauffeur_id,), "Chauffeur introuvable")
    db.execute("UPDATE chauffeurs SET actif = 0 WHERE id = ?", (chauffeur_id,))
    db.execute("UPDATE bus SET chauffeur_id = NULL WHERE chauffeur_id = ?", (chauffeur_id,))
    db.commit()
    return {"message": "Chauffeur désactivé et bus libéré", "id": chauffeur_id}


@router.get("/{chauffeur_id}/bus")
def bus_du_chauffeur(chauffeur_id: int, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    obtenir(db, "SELECT id FROM chauffeurs WHERE id = ?", (chauffeur_id,), "Chauffeur introuvable")
    return lister(db, "SELECT * FROM bus WHERE chauffeur_id = ? ORDER BY id", (chauffeur_id,))


@router.post("/{chauffeur_id}/affecter-bus")
def affecter_bus(
    chauffeur_id: int,
    affectation: AffectationBus,
    db: sqlite3.Connection = Depends(get_db),
    admin: dict = Depends(exiger_admin),
):
    obtenir(db, "SELECT id FROM chauffeurs WHERE id = ? AND actif = 1", (chauffeur_id,), "Chauffeur introuvable ou désactivé")
    bus = obtenir(db, "SELECT * FROM bus WHERE id = ? AND actif = 1", (affectation.bus_id,), "Bus introuvable ou désactivé")
    db.execute("UPDATE bus SET chauffeur_id = NULL WHERE chauffeur_id = ?", (chauffeur_id,))
    db.execute("UPDATE bus SET chauffeur_id = ? WHERE id = ?", (chauffeur_id, bus["id"]))
    db.commit()
    return obtenir(db, "SELECT * FROM bus WHERE id = ?", (bus["id"],))


@router.get("/{chauffeur_id}/trajets")
def trajets_du_chauffeur(
    chauffeur_id: int,
    statut: str | None = None,
    db: sqlite3.Connection = Depends(get_db),
    admin: dict = Depends(exiger_admin),
):
    obtenir(db, "SELECT id FROM chauffeurs WHERE id = ?", (chauffeur_id,), "Chauffeur introuvable")
    sql = """SELECT t.*, l.nom AS ligne_nom, b.immatriculation AS bus_immatriculation
             FROM trajets t
             JOIN lignes l ON l.id = t.ligne_id
             JOIN bus b ON b.id = t.bus_id
             WHERE t.chauffeur_id = ?"""
    params: list = [chauffeur_id]
    if statut:
        sql += " AND t.statut = ?"
        params.append(statut)
    sql += " ORDER BY t.date DESC, t.id DESC LIMIT 200"
    return lister(db, sql, tuple(params))
