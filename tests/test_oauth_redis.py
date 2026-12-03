import asyncio
import urllib.parse

from app.services import oauth as oauth_service


def _state_depuis_url(url: str) -> str:
    return urllib.parse.parse_qs(urllib.parse.urlparse(url).query)["state"][0]


def test_url_autorisation_google(client):
    r = client.get("/api/auth/oauth/google/autoriser")
    assert r.status_code == 200, r.text
    corps = r.json()
    assert "accounts.google.com" in corps["url"]
    assert corps["state"]
    oauth_service.verifier_state(corps["state"])  # ne doit pas lever


def test_callback_oauth_admin(client, monkeypatch, donnees_base):
    monkeypatch.setattr(oauth_service, "echanger_code_google", lambda code: {"access_token": "jeton-test"})
    monkeypatch.setattr(
        oauth_service,
        "infos_utilisateur_google",
        lambda jeton: {"email": "admin@ecole.fr", "email_verified": True, "name": "Admin"},
    )
    state = _state_depuis_url(client.get("/api/auth/oauth/google/autoriser").json()["url"])
    r = client.get("/api/auth/oauth/google/callback", params={"code": "abc", "state": state})
    assert r.status_code == 200, r.text
    assert r.json()["role"] == "admin"
    assert r.json()["email"] == "admin@ecole.fr"
    # le jeton émis est utilisable
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/api/auth/moi", headers=h).status_code == 200


def test_callback_oauth_parent(client, monkeypatch, donnees_base):
    parent = donnees_base["parent"]
    monkeypatch.setattr(oauth_service, "echanger_code_google", lambda code: {"access_token": "jeton-test"})
    monkeypatch.setattr(
        oauth_service,
        "infos_utilisateur_google",
        lambda jeton: {"email": parent["email"], "email_verified": True, "name": "Parent"},
    )
    state = _state_depuis_url(client.get("/api/auth/oauth/google/autoriser").json()["url"])
    r = client.get("/api/auth/oauth/google/callback", params={"code": "abc", "state": state})
    assert r.status_code == 200, r.text
    assert r.json()["role"] == "parent"


def test_callback_oauth_email_inconnu_refuse(client, monkeypatch):
    monkeypatch.setattr(oauth_service, "echanger_code_google", lambda code: {"access_token": "jeton-test"})
    monkeypatch.setattr(
        oauth_service,
        "infos_utilisateur_google",
        lambda jeton: {"email": "inconnu@ailleurs.com", "email_verified": True},
    )
    state = _state_depuis_url(client.get("/api/auth/oauth/google/autoriser").json()["url"])
    r = client.get("/api/auth/oauth/google/callback", params={"code": "abc", "state": state})
    assert r.status_code == 403


def test_callback_oauth_state_invalide(client):
    r = client.get("/api/auth/oauth/google/callback", params={"code": "abc", "state": "faux-state"})
    assert r.status_code == 401


def test_hub_redis_repli_local_sans_redis():
    from app.services.tracking import HubRedis

    class FauxRedis:
        def publish(self, canal, message):
            raise ConnectionError("redis indisponible")

    async def aller():
        h = HubRedis("redis://localhost:6379/0", client=FauxRedis())
        file = await h.abonner()
        await h.publier("position", {"trajet_id": 9, "position": {"latitude": 1.0, "longitude": 2.0}})
        evt = await asyncio.wait_for(file.get(), timeout=2)
        await h.desabonner(file)
        return evt

    evt = asyncio.run(aller())
    assert evt["event"] == "position"
    assert evt["data"]["trajet_id"] == 9
