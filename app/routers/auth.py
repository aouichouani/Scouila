import sqlite3

from fastapi import APIRouter, Depends

from ..database import get_db, obtenir
from ..schemas import Connexion, TokenReponse
from ..security import (
    creer_token,
    exiger_utilisateur,
    hacher_mot_de_passe,
    verifier_mot_de_passe,
    exiger_admin,
)
from ..config import settings
from fastapi import HTTPException, status

router = APIRouter(prefix="/api/auth", tags=["Authentification"])


@router.post("/admin/connexion", response_model=TokenReponse)
def connexion_admin(donnees: Connexion, db: sqlite3.Connection = Depends(get_db)):
    admin = db.execute("SELECT * FROM admins WHERE email = ?", (donnees.email,)).fetchone()
    if admin is None or not verifier_mot_de_passe(donnees.mot_de_passe, admin["mot_de_passe_hash"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Identifiants invalides")
    token = creer_token(admin["id"], "admin", settings.token_duree_minutes_admin)
    return TokenReponse(access_token=token, role="admin", nom=admin["nom"])


@router.post("/parent/connexion", response_model=TokenReponse)
def connexion_parent(donnees: Connexion, db: sqlite3.Connection = Depends(get_db)):
    parent = db.execute("SELECT * FROM parents WHERE email = ? AND actif = 1", (donnees.email,)).fetchone()
    if parent is None or not verifier_mot_de_passe(donnees.mot_de_passe, parent["mot_de_passe_hash"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Identifiants invalides")
    token = creer_token(parent["id"], "parent", settings.token_duree_minutes_parent)
    return TokenReponse(access_token=token, role="parent", nom=f"{parent['prenom']} {parent['nom']}")


@router.get("/moi")
def moi(utilisateur: dict = Depends(exiger_utilisateur)):
    return utilisateur


@router.post("/admins", status_code=201)
def creer_admin(
    donnees: Connexion,
    db: sqlite3.Connection = Depends(get_db),
    admin: dict = Depends(exiger_admin),
):
    existe = db.execute("SELECT id FROM admins WHERE email = ?", (donnees.email,)).fetchone()
    if existe:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cet email est déjà utilisé par un administrateur")
    cur = db.execute(
        "INSERT INTO admins (nom, email, mot_de_passe_hash) VALUES (?, ?, ?)",
        ("Administrateur", donnees.email, hacher_mot_de_passe(donnees.mot_de_passe)),
    )
    db.commit()
    return obtenir(db, "SELECT id, nom, email, cree_le FROM admins WHERE id = ?", (cur.lastrowid,))


@router.get("/admins")
def lister_admins(db: sqlite3.Connection = Depends(get_db), admin: dict = Depends(exiger_admin)):
    return [dict(r) for r in db.execute("SELECT id, nom, email, cree_le FROM admins ORDER BY id").fetchall()]
