import json
import secrets
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import HTTPException, status

from ..config import settings
from ..security import creer_token

URL_AUTORISATION_GOOGLE = "https://accounts.google.com/o/oauth2/v2/auth"
URL_JETON_GOOGLE = "https://oauth2.googleapis.com/token"
URL_INFOS_GOOGLE = "https://www.googleapis.com/oauth2/v3/userinfo"
SCOPES_GOOGLE = "openid email profile"
DUREE_STATE_SECONDES = 600


def _maintenant() -> datetime:
    return datetime.now(timezone.utc)


def url_autorisation_google() -> tuple[str, str]:
    """Construit l'URL de consentement Google ; retourne (url, state signé)."""
    if not settings.oauth_google_client_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="OAuth Google non configuré (OAUTH_GOOGLE_CLIENT_ID/SECRET manquants)",
        )
    state = jwt.encode(
        {"purpose": "oauth_state", "nonce": secrets.token_hex(8), "exp": _maintenant() + timedelta(seconds=DUREE_STATE_SECONDES)},
        settings.jwt_secret,
        algorithm=settings.jwt_algorithme,
    )
    params = {
        "client_id": settings.oauth_google_client_id,
        "redirect_uri": settings.oauth_google_redirect_uri,
        "response_type": "code",
        "scope": SCOPES_GOOGLE,
        "state": state,
        "access_type": "offline",
        "prompt": "consent",
    }
    return f"{URL_AUTORISATION_GOOGLE}?{urllib.parse.urlencode(params)}", state


def verifier_state(state: str) -> None:
    try:
        payload = jwt.decode(state, settings.jwt_secret, algorithms=[settings.jwt_algorithme])
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="State OAuth invalide ou expiré")
    if payload.get("purpose") != "oauth_state":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="State OAuth invalide")


def _post_form(url: str, donnees: dict) -> dict:
    corps = urllib.parse.urlencode(donnees).encode("utf-8")
    req = urllib.request.Request(url, data=corps, method="POST")
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    try:
        with urllib.request.urlopen(req, timeout=20) as reponse:
            return json.loads(reponse.read().decode("utf-8"))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Échec de l'échange de code avec le fournisseur OAuth : {exc}",
        )


def _get_json(url: str, jeton: str) -> dict:
    req = urllib.request.Request(url, method="GET")
    req.add_header("Authorization", f"Bearer {jeton}")
    try:
        with urllib.request.urlopen(req, timeout=20) as reponse:
            return json.loads(reponse.read().decode("utf-8"))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Échec de la récupération du profil OAuth : {exc}",
        )


def echanger_code_google(code: str) -> dict:
    return _post_form(
        URL_JETON_GOOGLE,
        {
            "code": code,
            "client_id": settings.oauth_google_client_id,
            "client_secret": settings.oauth_google_client_secret,
            "redirect_uri": settings.oauth_google_redirect_uri,
            "grant_type": "authorization_code",
        },
    )


def infos_utilisateur_google(jeton_acces: str) -> dict:
    return _get_json(URL_INFOS_GOOGLE, jeton_acces)


def connexion_oauth_google(code: str, state: str, db) -> dict:
    """Vérifie le state, échange le code, retrouve le compte (admin ou parent) par email, émet un JWT."""
    verifier_state(state)
    if not settings.oauth_google_client_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="OAuth Google non configuré (OAUTH_GOOGLE_CLIENT_ID/SECRET manquants)",
        )
    jetons = echanger_code_google(code)
    jeton_acces = jetons.get("access_token")
    if not jeton_acces:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Le fournisseur n'a pas renvoyé de jeton d'accès")
    infos = infos_utilisateur_google(jeton_acces)
    email = (infos.get("email") or "").strip().lower()
    if not email:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Aucun email renvoyé par le fournisseur OAuth")
    if infos.get("email_verified") is False:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="L'adresse email du fournisseur n'est pas vérifiée")
    if settings.oauth_allowed_domains:
        domaines = {d.strip().lower() for d in settings.oauth_allowed_domains.split(",") if d.strip()}
        domaine = email.split("@")[-1]
        if domaine not in domaines:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Domaine '{domaine}' non autorisé pour la connexion OAuth",
            )
    admin = db.execute("SELECT * FROM admins WHERE email = ?", (email,)).fetchone()
    if admin is not None:
        return {
            "access_token": creer_token(admin["id"], "admin", settings.token_duree_minutes_admin),
            "token_type": "bearer",
            "role": "admin",
            "nom": admin["nom"],
            "email": email,
        }
    parent = db.execute("SELECT * FROM parents WHERE email = ? AND actif = 1", (email,)).fetchone()
    if parent is not None:
        return {
            "access_token": creer_token(parent["id"], "parent", settings.token_duree_minutes_parent),
            "token_type": "bearer",
            "role": "parent",
            "nom": f"{parent['prenom']} {parent['nom']}",
            "email": email,
        }
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Aucun compte (admin ou parent) n'est associé à cet email — contactez l'administration de l'école",
    )
