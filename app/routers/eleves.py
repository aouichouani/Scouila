import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..database import get_db, lister, obtenir
from ..schemas import EleveCree, EleveModifie
from ..security import exiger_admin

router = APIRouter(prefix="/api/eleves", tags=["Élèves"])


@router.get("")
def lister_eleves(
    q: str | None = None,
    parent_id: int | None = None,
    actif: bool | None = None,
    limite: int = Query(default=100, ge=1, le=500),
    decalage: int = Query(default=0, ge=0),
    db: sqlite3.Connection = Depends(get_db),
    admin: dict = Depends(exiger_admin),
):
    sql = """SELECT e.*, p.nom AS parent_nom, p.prenom AS parent_prenom, p.telephone AS parent_telephone,
                    a.nom AS arret_nom
             FROM eleves e
             JOIN parents p ON p.id = e.parent_id
             LEFT JOIN arrets a ON a.id = e.arret_id
             WHERE 1=1"""
    params: list = []
    if parent_id is not None:
        sql += " AND e.parent_id = ?"
        params.append(parent_id)
    if actif is not None:
        sql += " AND e.actif = ?"
        params.append(1 if actif else 0)
    if q:
        sql += " AND (e.nom LIKE ? OR e.prenom LIKE ? OR e.classe LIKE ?)"
        like = f"%{q}%"
        params += [like, like, like]
    sql += " ORDER BY e.id LIMIT ? OFFSET ?"
    params += [limite, decalage]
    return lister(db, sql, tuple(params))


@router.post("", status_code=201)
def creer_eleve(donnees: EleveCree, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    obtenir(db, "SELECT id FROM parents WHERE id = ? AND actif = 1", (donnees.parent_id,), "Parent introuvable ou désactivé")
    if donnees.arret_id is not None:
        obtenir(db, "SELECT id FROM arrets WHERE id = ?", (donnees.arret_id,), "Arrêt introuvable")
    cur = db.execute(
        """INSERT INTO eleves (parent_id, nom, prenom, date_naissance, classe, adresse_ramassage, arret_id)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (donnees.parent_id, donnees.nom, donnees.prenom, donnees.date_naissance,
         donnees.classe, donnees.adresse_ramassage, donnees.arret_id),
    )
    db.commit()
    return obtenir(db, "SELECT * FROM eleves WHERE id = ?", (cur.lastrowid,))


@router.get("/{eleve_id}")
def obtenir_eleve(eleve_id: int, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    return obtenir(db, "SELECT * FROM eleves WHERE id = ?", (eleve_id,), "Élève introuvable")


@router.patch("/{eleve_id}")
def modifier_eleve(
    eleve_id: int,
    donnees: EleveModifie,
    db: sqlite3.Connection = Depends(get_db),
    admin: dict = Depends(exiger_admin),
):
    obtenir(db, "SELECT id FROM eleves WHERE id = ?", (eleve_id,), "Élève introuvable")
    champs = donnees.model_dump(exclude_unset=True)
    if "parent_id" in champs and champs["parent_id"] is not None:
        obtenir(db, "SELECT id FROM parents WHERE id = ? AND actif = 1", (champs["parent_id"],), "Parent introuvable ou désactivé")
    if "arret_id" in champs and champs["arret_id"] is not None:
        obtenir(db, "SELECT id FROM arrets WHERE id = ?", (champs["arret_id"],), "Arrêt introuvable")
    if "actif" in champs and champs["actif"] is not None:
        champs["actif"] = 1 if champs["actif"] else 0
    if champs:
        sql = "UPDATE eleves SET " + ", ".join(f"{c} = ?" for c in champs) + " WHERE id = ?"
        db.execute(sql, (*champs.values(), eleve_id))
        db.commit()
    return obtenir(db, "SELECT * FROM eleves WHERE id = ?", (eleve_id,))


@router.delete("/{eleve_id}")
def desactiver_eleve(eleve_id: int, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    obtenir(db, "SELECT id FROM eleves WHERE id = ?", (eleve_id,), "Élève introuvable")
    db.execute("UPDATE eleves SET actif = 0 WHERE id = ?", (eleve_id,))
    db.commit()
    return {"message": "Élève désactivé", "id": eleve_id}


@router.get("/{eleve_id}/inscriptions")
def inscriptions_eleve(eleve_id: int, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    obtenir(db, "SELECT id FROM eleves WHERE id = ?", (eleve_id,), "Élève introuvable")
    return lister(db, "SELECT * FROM inscriptions WHERE eleve_id = ? ORDER BY id DESC", (eleve_id,))


@router.get("/{eleve_id}/evenements")
def historique_eleve(eleve_id: int, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    obtenir(db, "SELECT id FROM eleves WHERE id = ?", (eleve_id,), "Élève introuvable")
    return lister(
        db,
        """SELECT ev.*, t.date AS trajet_date, t.type AS trajet_type, t.statut AS trajet_statut,
                  a.nom AS arret_nom
           FROM evenements_transport ev
           JOIN trajets t ON t.id = ev.trajet_id
           LEFT JOIN arrets a ON a.id = ev.arret_id
           WHERE ev.eleve_id = ? ORDER BY ev.id DESC LIMIT 200""",
        (eleve_id,),
    )
