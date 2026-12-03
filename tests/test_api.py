def test_sante(client):
    r = client.get("/api/sante")
    assert r.status_code == 200
    assert r.json()["statut"] == "ok"


def test_connexion_admin(client):
    r = client.post("/api/auth/admin/connexion", json={"email": "admin@ecole.fr", "mot_de_passe": "mauvais"})
    assert r.status_code == 401
    r = client.post("/api/auth/admin/connexion", json={"email": "admin@ecole.fr", "mot_de_passe": "adminpass123"})
    assert r.status_code == 200
    assert r.json()["role"] == "admin"


def test_acces_sans_token(client):
    assert client.get("/api/parents").status_code == 401
    assert client.get("/api/admin/tableau-de-bord").status_code == 401


def test_flux_inscription_paiement(client, admin_headers, donnees_base):
    ins_id = donnees_base["inscription"]["id"]

    r = client.get(f"/api/inscriptions/{ins_id}/solde", headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["statut_paiement"] == "en_attente"
    assert r.json()["reste_a_payer"] == 100.0

    r = client.post(f"/api/inscriptions/{ins_id}/paiements", headers=admin_headers,
                    json={"montant": 40.0, "methode": "carte", "reference": "CB-001"})
    assert r.status_code == 201, r.text
    assert r.json()["inscription"]["statut_paiement"] == "partiel"

    r = client.post(f"/api/inscriptions/{ins_id}/paiements", headers=admin_headers,
                    json={"montant": 60.0, "methode": "especes"})
    assert r.status_code == 201, r.text
    assert r.json()["inscription"]["statut_paiement"] == "paye"

    r = client.get(f"/api/inscriptions/{ins_id}/solde", headers=admin_headers)
    assert r.json()["paye"] == 100.0
    assert r.json()["reste_a_payer"] == 0

    paiements = client.get(f"/api/inscriptions/{ins_id}/paiements", headers=admin_headers).json()
    assert len(paiements) == 2


def test_inscription_double_annee_refusee(client, admin_headers, donnees_base):
    r = client.post("/api/inscriptions", headers=admin_headers, json={
        "eleve_id": donnees_base["eleve"]["id"], "annee_scolaire": "2025-2026", "tarif": 50.0,
    })
    assert r.status_code == 409


def test_affectation_bus_chauffeur(client, admin_headers, donnees_base):
    bus_id = donnees_base["bus"]["id"]
    chauffeur_id = donnees_base["chauffeur"]["id"]
    buses = client.get(f"/api/chauffeurs/{chauffeur_id}/bus", headers=admin_headers).json()
    assert any(b["id"] == bus_id for b in buses)
    bus = client.get(f"/api/bus/{bus_id}", headers=admin_headers).json()
    assert bus["chauffeur_nom"] == "Martin"


def test_cycle_trajet_position_evenement_alertes(client, admin_headers, donnees_base):
    ligne = donnees_base["ligne"]
    bus = donnees_base["bus"]
    chauffeur = donnees_base["chauffeur"]
    eleve = donnees_base["eleve"]
    arret = donnees_base["arrets"][0]

    r = client.post("/api/trajets", headers=admin_headers, json={
        "ligne_id": ligne["id"], "bus_id": bus["id"], "chauffeur_id": chauffeur["id"],
        "date": "2025-11-24", "heure_prevue": "07:30", "type": "maison_ecole",
    })
    assert r.status_code == 201, r.text
    trajet = r.json()
    assert trajet["statut"] == "planifie"
    trajet_id = trajet["id"]

    r = client.post(f"/api/trajets/{trajet_id}/position", headers=admin_headers,
                    json={"latitude": 48.85, "longitude": 2.35})
    assert r.status_code == 400  # trajet pas encore en cours

    r = client.post(f"/api/trajets/{trajet_id}/demarrer", headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["statut"] == "en_cours"

    r = client.post(f"/api/trajets/{trajet_id}/position", headers=admin_headers,
                    json={"latitude": 48.8566, "longitude": 2.3522, "vitesse": 25.0})
    assert r.status_code == 201, r.text

    r = client.get(f"/api/trajets/{trajet_id}/position-actuelle", headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["latitude"] == 48.8566

    r = client.post(f"/api/trajets/{trajet_id}/evenements", headers=admin_headers, json={
        "eleve_id": eleve["id"], "type": "embarque", "arret_id": arret["id"],
        "latitude": 48.8566, "longitude": 2.3522,
    })
    assert r.status_code == 201, r.text
    corps = r.json()
    canaux = {a["canal"] for a in corps["alertes_envoyees"]}
    assert canaux == {"email", "sms"}  # parent a activé les deux canaux
    assert all(a["statut"] == "envoyee" for a in corps["alertes_envoyees"])
    assert "Lucas" in corps["alertes_envoyees"][0]["message"]

    r = client.post(f"/api/trajets/{trajet_id}/evenements", headers=admin_headers, json={
        "eleve_id": eleve["id"], "type": "depose", "arret_id": donnees_base["arrets"][1]["id"],
    })
    assert r.status_code == 201

    r = client.get(f"/api/trajets/{trajet_id}/suivi", headers=admin_headers)
    assert r.status_code == 200
    suivi = r.json()
    assert suivi["trajet"]["statut"] == "en_cours"
    assert suivi["position_actuelle"] is not None
    assert suivi["eleves_embarques"] == 1
    assert suivi["eleves_deposes"] == 1
    assert suivi["eleves_a_bord"] == 0
    assert len(suivi["evenements"]) == 2

    r = client.get("/api/trajets/en-cours", headers=admin_headers)
    assert any(t["id"] == trajet_id for t in r.json())

    r = client.post(f"/api/trajets/{trajet_id}/terminer", headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["statut"] == "termine"

    r = client.get("/api/trajets/en-cours", headers=admin_headers)
    assert all(t["id"] != trajet_id for t in r.json())


def test_alertes_listees_et_parent_voit_les_siennes(client, admin_headers, donnees_base):
    parent = donnees_base["parent"]
    alertes = client.get(f"/api/alertes?parent_id={parent['id']}", headers=admin_headers).json()
    assert len(alertes) >= 2

    r = client.post("/api/auth/parent/connexion", json={
        "email": parent["email"], "mot_de_passe": "parentpass123",
    })
    assert r.status_code == 200
    parent_token = r.json()["access_token"]
    ph = {"Authorization": f"Bearer {parent_token}"}

    r = client.get("/api/alertes/mes-alertes", headers=ph)
    assert r.status_code == 200
    assert len(r.json()) == len(alertes)

    r = client.get("/api/parents/moi/eleves", headers=ph)
    assert r.status_code == 200
    assert r.json()[0]["prenom"] == "Lucas"

    r = client.get("/api/parents", headers=ph)
    assert r.status_code == 403  # un parent n'accède pas à la liste admin


def test_alerte_test_et_renvoi(client, admin_headers, donnees_base):
    parent = donnees_base["parent"]
    r = client.post("/api/alertes/test", headers=admin_headers, json={
        "parent_id": parent["id"], "canal": "email", "message": "Test d'alerte",
    })
    assert r.status_code == 201
    assert r.json()["statut"] == "envoyee"


def test_tableau_de_bord(client, admin_headers, donnees_base):
    r = client.get("/api/admin/tableau-de-bord", headers=admin_headers)
    assert r.status_code == 200
    tdb = r.json()
    assert tdb["parents_actifs"] >= 1
    assert tdb["eleves_actifs"] >= 1
    assert tdb["bus_actifs"] >= 1
    assert tdb["paiements_du_jour"] == 100.0


def test_hub_temps_reel():
    import asyncio

    from app.services.tracking import HubTempsReel

    async def aller():
        h = HubTempsReel()
        file = await h.abonner()
        await h.publier("position", {"trajet_id": 1, "position": {"latitude": 1.0, "longitude": 2.0}})
        evt = await asyncio.wait_for(file.get(), timeout=2)
        await h.desabonner(file)
        return evt

    evt = asyncio.run(aller())
    assert evt["event"] == "position"
    assert evt["data"]["trajet_id"] == 1
