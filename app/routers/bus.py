import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..database import get_db, lister, obtenir
from ..schemas import AffectationChauffeur, BusCree, BusModifie
from ..security import exiger_admin

router = APIRouter(prefix="/api/bus", tags=["Bus"])


@router.get("")
def lister_bus(
    q: str | None = None,
    actif: bool | None = None,
    chauffeur_id: int | None = None,
    limite: int = Query(default=100, ge=1, le=500),
    decalage: int = Query(default=0, ge=0),
    db: sqlite3.Connection = Depends(get_db),
    admin: dict = Depends(exiger_admin),
):
    sql = """SELECT b.*, c.nom AS chauffeur_nom, c.prenom AS chauffeur_prenom, c.telephone AS chauffeur_telephone
             FROM bus b LEFT JOIN chauffeurs c ON c.id = b.chauffeur_id
             WHERE 1=1"""
    params: list = []
    if actif is not None:
        sql += " AND b.actif = ?"
        params.append(1 if actif else 0)
    if chauffeur_id is not None:
        sql += " AND b.chauffeur_id = ?"
        params.append(chauffeur_id)
    if q:
        sql += " AND (b.immatriculation LIKE ? OR b.marque LIKE ? OR b.modele LIKE ?)"
        like = f"%{q}%"
        params += [like, like, like]
    sql += " ORDER BY b.id LIMIT ? OFFSET ?"
    params += [limite, decalage]
    return lister(db, sql, tuple(params))


@router.post("", status_code=201)
def creer_bus(donnees: BusCree, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    existe = db.execute("SELECT id FROM bus WHERE immatriculation = ?", (donnees.immatriculation,)).fetchone()
    if existe:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cette immatriculation existe déjà")
    if donnees.chauffeur_id is not None:
        obtenir(db, "SELECT id FROM chauffeurs WHERE id = ? AND actif = 1", (donnees.chauffeur_id,), "Chauffeur introuvable ou désactivé")
    cur = db.execute(
        "INSERT INTO bus (immatriculation, marque, modele, capacite, chauffeur_id) VALUES (?, ?, ?, ?, ?)",
        (donnees.immatriculation, donnees.marque, donnees.modele, donnees.capacite, donnees.chauffeur_id),
    )
    db.commit()
    return obtenir(db, "SELECT * FROM bus WHERE id = ?", (cur.lastrowid,))


@router.get("/{bus_id}")
def obtenir_bus(bus_id: int, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    return obtenir(db, """SELECT b.*, c.nom AS chauffeur_nom, c.prenom AS chauffeur_prenom
                          FROM bus b LEFT JOIN chauffeurs c ON c.id = b.chauffeur_id
                          WHERE b.id = ?""", (bus_id,), "Bus introuvable")


@router.patch("/{bus_id}")
def modifier_bus(
    bus_id: int,
    donnees: BusModifie,
    db: sqlite3.Connection = Depends(get_db),
    admin: dict = Depends(exiger_admin),
):
    obtenir(db, "SELECT id FROM bus WHERE id = ?", (bus_id,), "Bus introuvable")
    champs = donnees.model_dump(exclude_unset=True)
    if "immatriculation" in champs and champs["immatriculation"] is not None:
        existe = db.execute(
            "SELECT id FROM bus WHERE immatriculation = ? AND id != ?", (champs["immatriculation"], bus_id)
        ).fetchone()
        if existe:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cette immatriculation existe déjà")
    if "chauffeur_id" in champs and champs["chauffeur_id"] is not None:
        obtenir(db, "SELECT id FROM chauffeurs WHERE id = ? AND actif = 1", (champs["chauffeur_id"],), "Chauffeur introuvable ou désactivé")
    if "actif" in champs and champs["actif"] is not None:
        champs["actif"] = 1 if champs["actif"] else 0
    if champs:
        sql = "UPDATE bus SET " + ", ".join(f"{c} = ?" for c in champs) + " WHERE id = ?"
        db.execute(sql, (*champs.values(), bus_id))
        db.commit()
    return obtenir(db, "SELECT * FROM bus WHERE id = ?", (bus_id,))


@router.delete("/{bus_id}")
def desactiver_bus(bus_id: int, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    obtenir(db, "SELECT id FROM bus WHERE id = ?", (bus_id,), "Bus introuvable")
    db.execute("UPDATE bus SET actif = 0, chauffeur_id = NULL WHERE id = ?", (bus_id,))
    db.commit()
    return {"message": "Bus désactivé", "id": bus_id}


@router.post("/{bus_id}/affecter-chauffeur")
def affecter_chauffeur(
    bus_id: int,
    affectation: AffectationChauffeur,
    db: sqlite3.Connection = Depends(get_db),
    admin: dict = Depends(exiger_admin),
):
    bus = obtenir(db, "SELECT * FROM bus WHERE id = ? AND actif = 1", (bus_id,), "Bus introuvable ou désactivé")
    obtenir(db, "SELECT id FROM chauffeurs WHERE id = ? AND actif = 1", (affectation.chauffeur_id,), "Chauffeur introuvable ou désactivé")
    db.execute("UPDATE bus SET chauffeur_id = NULL WHERE chauffeur_id = ?", (affectation.chauffeur_id,))
    db.execute("UPDATE bus SET chauffeur_id = ? WHERE id = ?", (affectation.chauffeur_id, bus["id"]))
    db.commit()
    return obtenir(db, "SELECT * FROM bus WHERE id = ?", (bus["id"],))


@router.get("/{bus_id}/trajets")
def trajets_du_bus(
    bus_id: int,
    statut: str | None = None,
    db: sqlite3.Connection = Depends(get_db),
    admin: dict = Depends(exiger_admin),
):
    obtenir(db, "SELECT id FROM bus WHERE id = ?", (bus_id,), "Bus introuvable")
    sql = """SELECT t.*, l.nom AS ligne_nom, c.nom AS chauffeur_nom, c.prenom AS chauffeur_prenom
             FROM trajets t
             JOIN lignes l ON l.id = t.ligne_id
             JOIN chauffeurs c ON c.id = t.chauffeur_id
             WHERE t.bus_id = ?"""
    params: list = [bus_id]
    if statut:
        sql += " AND t.statut = ?"
        params.append(statut)
    sql += " ORDER BY t.date DESC, t.id DESC LIMIT 200"
    return lister(db, sql, tuple(params))
