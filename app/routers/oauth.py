from fastapi import APIRouter, Depends

from ..database import get_db
from ..schemas import TokenReponse
from ..services import oauth as oauth_service

import sqlite3

router = APIRouter(prefix="/api/auth/oauth", tags=["Authentification OAuth"])


@router.get("/google/autoriser")
def autoriser_google():
    """Retourne l'URL de consentement Google (avec state signé anti-CSRF) vers laquelle rediriger le navigateur."""
    url, state = oauth_service.url_autorisation_google()
    return {"fournisseur": "google", "url": url, "state": state}


@router.get("/google/callback", response_model=TokenReponse)
def callback_google(code: str, state: str, db: sqlite3.Connection = Depends(get_db)):
    """Callback OAuth : échange le code contre le profil Google, émet un JWT pour le compte correspondant."""
    resultat = oauth_service.connexion_oauth_google(code, state, db)
    return resultat
