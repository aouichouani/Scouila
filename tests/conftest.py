import os
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="transport-test-")
os.environ["DATABASE_PATH"] = os.path.join(TMP, "test.db")
os.environ["JWT_SECRET"] = "secret-de-test"
os.environ["LOG_NOTIFICATIONS"] = os.path.join(TMP, "notifications.log")
os.environ["ADMIN_EMAIL"] = "admin@ecole.fr"
os.environ["ADMIN_PASSWORD"] = "adminpass123"
os.environ["SMS_PROVIDER"] = "log"
os.environ["OAUTH_GOOGLE_CLIENT_ID"] = "client-id-de-test"
os.environ["OAUTH_GOOGLE_CLIENT_SECRET"] = "secret-de-test"
os.environ["OAUTH_GOOGLE_REDIRECT_URI"] = "http://127.0.0.1:8000/api/auth/oauth/google/callback"

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.database import initialiser_db

initialiser_db()


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def admin_token(client):
    r = client.post("/api/auth/admin/connexion", json={"email": "admin@ecole.fr", "mot_de_passe": "adminpass123"})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


@pytest.fixture(scope="session")
def admin_headers(admin_token):
    return {"Authorization": f"Bearer {admin_token}"}


@pytest.fixture(scope="session")
def donnees_base(client, admin_headers):
    """Crée ligne + arrêts, parent, élève, chauffeur, bus, inscription : retourne les id."""
    r = client.post("/api/lignes", headers=admin_headers, json={
        "nom": "Ligne 1 - Quartier Nord",
        "type": "maison_ecole",
        "arrets": [
            {"nom": "Arrêt Mairie", "adresse": "1 rue de la Mairie", "latitude": 48.8566, "longitude": 2.3522, "ordre": 1},
            {"nom": "Arrêt École", "adresse": "10 avenue de l'École", "latitude": 48.8600, "longitude": 2.3400, "ordre": 2},
        ],
    })
    assert r.status_code == 201, r.text
    ligne = r.json()
    arrets = client.get(f"/api/lignes/{ligne['id']}/arrets", headers=admin_headers).json()

    r = client.post("/api/parents", headers=admin_headers, json={
        "nom": "Dupont", "prenom": "Marie", "email": "marie.dupont@gmail.com",
        "telephone": "+33600000001", "adresse": "5 rue des Lilas",
        "mot_de_passe": "parentpass123", "notif_email": True, "notif_sms": True,
    })
    assert r.status_code == 201, r.text
    parent = r.json()
    assert "mot_de_passe_hash" not in parent

    r = client.post("/api/eleves", headers=admin_headers, json={
        "parent_id": parent["id"], "nom": "Dupont", "prenom": "Lucas",
        "date_naissance": "2015-04-10", "classe": "CE2",
        "adresse_ramassage": "5 rue des Lilas", "arret_id": arrets[0]["id"],
    })
    assert r.status_code == 201, r.text
    eleve = r.json()

    r = client.post("/api/chauffeurs", headers=admin_headers, json={
        "nom": "Martin", "prenom": "Jean", "telephone": "+33600000002",
        "email": "jean.martin@orange.fr", "numero_permis": "PERMIS-001",
    })
    assert r.status_code == 201, r.text
    chauffeur = r.json()

    r = client.post("/api/bus", headers=admin_headers, json={
        "immatriculation": "AB-123-CD", "marque": "Renault", "modele": "Master", "capacite": 30,
    })
    assert r.status_code == 201, r.text
    bus = r.json()

    r = client.post(f"/api/bus/{bus['id']}/affecter-chauffeur", headers=admin_headers,
                    json={"chauffeur_id": chauffeur["id"]})
    assert r.status_code == 200, r.text
    assert r.json()["chauffeur_id"] == chauffeur["id"]

    r = client.post("/api/inscriptions", headers=admin_headers, json={
        "eleve_id": eleve["id"], "ligne_id": ligne["id"], "arret_id": arrets[0]["id"],
        "annee_scolaire": "2025-2026", "tarif": 100.0,
    })
    assert r.status_code == 201, r.text
    inscription = r.json()

    return {
        "ligne": ligne, "arrets": arrets, "parent": parent, "eleve": eleve,
        "chauffeur": chauffeur, "bus": bus, "inscription": inscription,
    }
