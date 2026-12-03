import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import settings
from .database import get_db, obtenir

import sqlite3

ITERATIONS_PBKDF2 = 200_000
bearer = HTTPBearer(auto_error=False)


def hacher_mot_de_passe(mot_de_passe: str) -> str:
    sel = secrets.token_hex(16)
    empreinte = hashlib.pbkdf2_hmac("sha256", mot_de_passe.encode("utf-8"), bytes.fromhex(sel), ITERATIONS_PBKDF2)
    return f"pbkdf2_sha256${ITERATIONS_PBKDF2}${sel}${empreinte.hex()}"


def verifier_mot_de_passe(mot_de_passe: str, stockage: str) -> bool:
    try:
        algo, iterations, sel, empreinte = stockage.split("$")
        calcul = hashlib.pbkdf2_hmac("sha256", mot_de_passe.encode("utf-8"), bytes.fromhex(sel), int(iterations))
        return hmac.compare_digest(calcul.hex(), empreinte)
    except (ValueError, TypeError):
        return False


def creer_token(sujet_id: int, role: str, duree_minutes: int) -> str:
    maintenant = datetime.now(timezone.utc)
    payload = {
        "sub": str(sujet_id),
        "role": role,
        "iat": maintenant,
        "exp": maintenant + timedelta(minutes=duree_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithme)


def decoder_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithme])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Jeton expiré")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Jeton invalide")


def _extraire_token(credentials: HTTPAuthorizationCredentials | None) -> str:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentification requise",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return credentials.credentials


def exiger_admin(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: sqlite3.Connection = Depends(get_db),
) -> dict:
    payload = decoder_token(_extraire_token(credentials))
    if payload.get("role") != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Réservé à l'administration")
    return obtenir(db, "SELECT id, nom, email, cree_le FROM admins WHERE id = ?", (int(payload["sub"]),), "Administrateur introuvable")


def exiger_parent(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: sqlite3.Connection = Depends(get_db),
) -> dict:
    payload = decoder_token(_extraire_token(credentials))
    if payload.get("role") != "parent":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Réservé aux parents")
    parent = obtenir(db, "SELECT * FROM parents WHERE id = ? AND actif = 1", (int(payload["sub"]),), "Parent introuvable ou désactivé")
    return parent


def exiger_utilisateur(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: sqlite3.Connection = Depends(get_db),
) -> dict:
    payload = decoder_token(_extraire_token(credentials))
    role = payload.get("role")
    sujet = int(payload["sub"])
    if role == "admin":
        return {"role": "admin", **obtenir(db, "SELECT id, nom, email, cree_le FROM admins WHERE id = ?", (sujet,), "Administrateur introuvable")}
    if role == "parent":
        parent = obtenir(db, "SELECT * FROM parents WHERE id = ? AND actif = 1", (sujet,), "Parent introuvable ou désactivé")
        parent.pop("mot_de_passe_hash", None)
        return {"role": "parent", **parent}
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Jeton invalide")
