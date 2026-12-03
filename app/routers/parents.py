import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..database import get_db, lister, obtenir
from ..schemas import ParentCree, ParentModifie, PreferencesNotifications
from ..security import exiger_admin, exiger_parent, hacher_mot_de_passe

router = APIRouter(prefix="/api/parents", tags=["Parents"])


def parent_public(p: dict) -> dict:
    p = dict(p)
    p.pop("mot_de_passe_hash", None)
    return p


@router.get("")
def lister_parents(
    q: str | None = None,
    actif: bool | None = None,
    limite: int = Query(default=100, ge=1, le=500),
    decalage: int = Query(default=0, ge=0),
    db: sqlite3.Connection = Depends(get_db),
    admin: dict = Depends(exiger_admin),
):
    sql = "SELECT * FROM parents WHERE 1=1"
    params: list = []
    if actif is not None:
        sql += " AND actif = ?"
        params.append(1 if actif else 0)
    if q:
        sql += " AND (nom LIKE ? OR prenom LIKE ? OR email LIKE ? OR telephone LIKE ?)"
        like = f"%{q}%"
        params += [like, like, like, like]
    sql += " ORDER BY id LIMIT ? OFFSET ?"
    params += [limite, decalage]
    return [parent_public(p) for p in lister(db, sql, tuple(params))]


@router.post("", status_code=201)
def creer_parent(donnees: ParentCree, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    existe = db.execute("SELECT id FROM parents WHERE email = ?", (donnees.email,)).fetchone()
    if existe:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Un parent utilise déjà cet email")
    cur = db.execute(
        """INSERT INTO parents (nom, prenom, email, telephone, adresse, mot_de_passe_hash, notif_email, notif_sms)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            donnees.nom, donnees.prenom, donnees.email, donnees.telephone, donnees.adresse,
            hacher_mot_de_passe(donnees.mot_de_passe),
            1 if donnees.notif_email else 0, 1 if donnees.notif_sms else 0,
        ),
    )
    db.commit()
    return parent_public(obtenir(db, "SELECT * FROM parents WHERE id = ?", (cur.lastrowid,)))


@router.get("/moi/profil")
def mon_profil(db: sqlite3.Connection = Depends(get_db), parent: dict = Depends(exiger_parent)):
    return parent_public(obtenir(db, "SELECT * FROM parents WHERE id = ?", (parent["id"],)))


@router.put("/moi/preferences")
def mes_preferences(
    prefs: PreferencesNotifications,
    db: sqlite3.Connection = Depends(get_db),
    parent: dict = Depends(exiger_parent),
):
    db.execute(
        "UPDATE parents SET notif_email = ?, notif_sms = ? WHERE id = ?",
        (1 if prefs.notif_email else 0, 1 if prefs.notif_sms else 0, parent["id"]),
    )
    db.commit()
    return parent_public(obtenir(db, "SELECT * FROM parents WHERE id = ?", (parent["id"],)))


@router.get("/moi/eleves")
def mes_eleves(db: sqlite3.Connection = Depends(get_db), parent: dict = Depends(exiger_parent)):
    return lister(db, "SELECT * FROM eleves WHERE parent_id = ? ORDER BY id", (parent["id"],))


@router.get("/moi/inscriptions")
def mes_inscriptions(db: sqlite3.Connection = Depends(get_db), parent: dict = Depends(exiger_parent)):
    return lister(
        db,
        """SELECT i.*, e.nom AS eleve_nom, e.prenom AS eleve_prenom, e.classe AS eleve_classe
           FROM inscriptions i JOIN eleves e ON e.id = i.eleve_id
           WHERE i.parent_id = ? ORDER BY i.id DESC""",
        (parent["id"],),
    )


@router.get("/{parent_id}")
def obtenir_parent(parent_id: int, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    return parent_public(obtenir(db, "SELECT * FROM parents WHERE id = ?", (parent_id,), "Parent introuvable"))


@router.patch("/{parent_id}")
def modifier_parent(
    parent_id: int,
    donnees: ParentModifie,
    db: sqlite3.Connection = Depends(get_db),
    admin: dict = Depends(exiger_admin),
):
    obtenir(db, "SELECT id FROM parents WHERE id = ?", (parent_id,), "Parent introuvable")
    champs = donnees.model_dump(exclude_unset=True)
    if "mot_de_passe" in champs and champs["mot_de_passe"] is not None:
        champs["mot_de_passe_hash"] = hacher_mot_de_passe(champs.pop("mot_de_passe"))
    else:
        champs.pop("mot_de_passe", None)
    if "notif_email" in champs:
        champs["notif_email"] = 1 if champs["notif_email"] else 0
    if "notif_sms" in champs:
        champs["notif_sms"] = 1 if champs["notif_sms"] else 0
    if "actif" in champs:
        champs["actif"] = 1 if champs["actif"] else 0
    if champs:
        sql = "UPDATE parents SET " + ", ".join(f"{c} = ?" for c in champs) + " WHERE id = ?"
        db.execute(sql, (*champs.values(), parent_id))
        db.commit()
    return parent_public(obtenir(db, "SELECT * FROM parents WHERE id = ?", (parent_id,)))


@router.put("/{parent_id}/preferences")
def definir_preferences(
    parent_id: int,
    prefs: PreferencesNotifications,
    db: sqlite3.Connection = Depends(get_db),
    admin: dict = Depends(exiger_admin),
):
    obtenir(db, "SELECT id FROM parents WHERE id = ?", (parent_id,), "Parent introuvable")
    db.execute(
        "UPDATE parents SET notif_email = ?, notif_sms = ? WHERE id = ?",
        (1 if prefs.notif_email else 0, 1 if prefs.notif_sms else 0, parent_id),
    )
    db.commit()
    return parent_public(obtenir(db, "SELECT * FROM parents WHERE id = ?", (parent_id,)))


@router.delete("/{parent_id}")
def desactiver_parent(parent_id: int, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    obtenir(db, "SELECT id FROM parents WHERE id = ?", (parent_id,), "Parent introuvable")
    db.execute("UPDATE parents SET actif = 0 WHERE id = ?", (parent_id,))
    db.commit()
    return {"message": "Parent désactivé", "id": parent_id}


@router.get("/{parent_id}/eleves")
def eleves_du_parent(parent_id: int, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    obtenir(db, "SELECT id FROM parents WHERE id = ?", (parent_id,), "Parent introuvable")
    return lister(db, "SELECT * FROM eleves WHERE parent_id = ? ORDER BY id", (parent_id,))


@router.get("/{parent_id}/inscriptions")
def inscriptions_du_parent(parent_id: int, db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    obtenir(db, "SELECT id FROM parents WHERE id = ?", (parent_id,), "Parent introuvable")
    return lister(
        db,
        """SELECT i.*, e.nom AS eleve_nom, e.prenom AS eleve_prenom, e.classe AS eleve_classe
           FROM inscriptions i JOIN eleves e ON e.id = i.eleve_id
           WHERE i.parent_id = ? ORDER BY i.id DESC""",
        (parent_id,),
    )
