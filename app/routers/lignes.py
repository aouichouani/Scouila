import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..database import get_db, lister, obtenir
from ..schemas import ArretCree, ArretModifie, LigneCree, LigneModifie
from ..security import exiger_admin

router = APIRouter(prefix="/api/lignes", tags=["Lignes et arrêts"])


@router.get("")
def lister_lignes(
    type: str | None = None,
    actif: bool | None = None,
    limite: int = Query(default=100, ge=1, le=500),
    decalage: int = Query(default=0, ge=0),
    db: sqlite3.Connection = Depends(get_db),
    admin: dict = Depends(exiger_admin),
):
    sql = "SELECT * FROM lignes WHERE 1=1"
    params: list = []
    if type:
        sql += " AND type = ?"
        params.append(type)
    if actif is not None:
        sql += " AND actif = ?"
        params.append(1 if actif else 0)
    sql += " ORDER BY id LIMIT ? OFFSET ?"
    params += [limite, decalage]
    return lister(db, sql, tuple(params))


@router.post("", status_code=201)
def creer_ligne(donnees: LigneCree, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    cur = db.execute(
        "INSERT INTO lignes (nom, type, description) VALUES (?, ?, ?)",
        (donnees.nom, donnees.type, donnees.description),
    )
    ligne_id = cur.lastrowid
    for arret in donnees.arrets:
        db.execute(
            "INSERT INTO arrets (ligne_id, nom, adresse, latitude, longitude, ordre) VALUES (?, ?, ?, ?, ?, ?)",
            (ligne_id, arret.nom, arret.adresse, arret.latitude, arret.longitude, arret.ordre),
        )
    db.commit()
    return obtenir(db, "SELECT * FROM lignes WHERE id = ?", (ligne_id,))


@router.get("/{ligne_id}")
def obtenir_ligne(ligne_id: int, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    return obtenir(db, "SELECT * FROM lignes WHERE id = ?", (ligne_id,), "Ligne introuvable")


@router.patch("/{ligne_id}")
def modifier_ligne(
    ligne_id: int,
    donnees: LigneModifie,
    db: sqlite3.Connection = Depends(get_db),
    admin: dict = Depends(exiger_admin),
):
    obtenir(db, "SELECT id FROM lignes WHERE id = ?", (ligne_id,), "Ligne introuvable")
    champs = donnees.model_dump(exclude_unset=True)
    if "actif" in champs and champs["actif"] is not None:
        champs["actif"] = 1 if champs["actif"] else 0
    if champs:
        sql = "UPDATE lignes SET " + ", ".join(f"{c} = ?" for c in champs) + " WHERE id = ?"
        db.execute(sql, (*champs.values(), ligne_id))
        db.commit()
    return obtenir(db, "SELECT * FROM lignes WHERE id = ?", (ligne_id,))


@router.delete("/{ligne_id}")
def desactiver_ligne(ligne_id: int, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    obtenir(db, "SELECT id FROM lignes WHERE id = ?", (ligne_id,), "Ligne introuvable")
    db.execute("UPDATE lignes SET actif = 0 WHERE id = ?", (ligne_id,))
    db.commit()
    return {"message": "Ligne désactivée", "id": ligne_id}


@router.get("/{ligne_id}/arrets")
def lister_arrets(ligne_id: int, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    obtenir(db, "SELECT id FROM lignes WHERE id = ?", (ligne_id,), "Ligne introuvable")
    return lister(db, "SELECT * FROM arrets WHERE ligne_id = ? ORDER BY ordre, id", (ligne_id,))


@router.post("/{ligne_id}/arrets", status_code=201)
def ajouter_arret(
    ligne_id: int,
    donnees: ArretCree,
    db: sqlite3.Connection = Depends(get_db),
    admin: dict = Depends(exiger_admin),
):
    obtenir(db, "SELECT id FROM lignes WHERE id = ?", (ligne_id,), "Ligne introuvable")
    cur = db.execute(
        "INSERT INTO arrets (ligne_id, nom, adresse, latitude, longitude, ordre) VALUES (?, ?, ?, ?, ?, ?)",
        (ligne_id, donnees.nom, donnees.adresse, donnees.latitude, donnees.longitude, donnees.ordre),
    )
    db.commit()
    return obtenir(db, "SELECT * FROM arrets WHERE id = ?", (cur.lastrowid,))


@router.patch("/{ligne_id}/arrets/{arret_id}")
def modifier_arret(
    ligne_id: int,
    arret_id: int,
    donnees: ArretModifie,
    db: sqlite3.Connection = Depends(get_db),
    admin: dict = Depends(exiger_admin),
):
    obtenir(db, "SELECT id FROM arrets WHERE id = ? AND ligne_id = ?", (arret_id, ligne_id), "Arrêt introuvable sur cette ligne")
    champs = donnees.model_dump(exclude_unset=True)
    if champs:
        sql = "UPDATE arrets SET " + ", ".join(f"{c} = ?" for c in champs) + " WHERE id = ?"
        db.execute(sql, (*champs.values(), arret_id))
        db.commit()
    return obtenir(db, "SELECT * FROM arrets WHERE id = ?", (arret_id,))


@router.delete("/{ligne_id}/arrets/{arret_id}")
def supprimer_arret(
    ligne_id: int,
    arret_id: int,
    db: sqlite3.Connection = Depends(get_db),
    admin: dict = Depends(exiger_admin),
):
    obtenir(db, "SELECT id FROM arrets WHERE id = ? AND ligne_id = ?", (arret_id, ligne_id), "Arrêt introuvable sur cette ligne")
    db.execute("UPDATE eleves SET arret_id = NULL WHERE arret_id = ?", (arret_id,))
    db.execute("DELETE FROM arrets WHERE id = ?", (arret_id,))
    db.commit()
    return {"message": "Arrêt supprimé", "id": arret_id}


@router.get("/{ligne_id}/eleves")
def eleves_de_la_ligne(ligne_id: int, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    obtenir(db, "SELECT id FROM lignes WHERE id = ?", (ligne_id,), "Ligne introuvable")
    return lister(
        db,
        """SELECT e.*, a.nom AS arret_nom, p.nom AS parent_nom, p.prenom AS parent_prenom, p.telephone AS parent_telephone
           FROM eleves e
           JOIN parents p ON p.id = e.parent_id
           LEFT JOIN arrets a ON a.id = e.arret_id
           WHERE (e.arret_id IN (SELECT id FROM arrets WHERE ligne_id = ?) OR e.id IN (
                  SELECT eleve_id FROM inscriptions WHERE ligne_id = ?))
           ORDER BY e.id""",
        (ligne_id, ligne_id),
    )
