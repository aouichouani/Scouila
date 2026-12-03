# API Transport Scolaire

API REST **multi-OS** (Windows / macOS / Linux — aucun code spécifique à un système) pour la gestion du
transport scolaire **maison → école** et **école → maison**, administrée par l'administration de l'école :

- **Parents** : comptes, préférences de notification (courriel / SMS)
- **Élèves** : rattachement à un parent, à une ligne et à un arrêt de ramassage
- **Inscriptions & paiements** : tarif par année scolaire, paiements fractionnés, solde et statut (`en_attente`, `partiel`, `paye`)
- **Chauffeurs & bus** : gestion des chauffeurs avec **affectation des bus**
- **Lignes & arrêts** : lignes aller/retour avec arrêts ordonnés et coordonnées GPS
- **Trajets** : planification, démarrage, position GPS du bus, événements (embarqué / déposé / absent)
- **Suivi temps réel** : flux SSE (Server-Sent Events) avec la **position du bus en direct**
- **Alertes** : courriel et/ou SMS automatiques envoyés aux parents (selon leurs préférences) à chaque
  événement, avec trace dans la table `alertes`

## Stack

Python 3.12 + FastAPI + Uvicorn + SQLite (fichier local) + JWT (PyJWT) + hash PBKDF2.
100 % portable : mêmes commandes sur Windows, macOS et Linux. Docker fourni en option.

## Installation

```bash
# 1. Créer un environnement virtuel (recommandé)
python -m venv .venv
# Windows : .venv\Scripts\activate   |   macOS/Linux : source .venv/bin/activate

# 2. Installer les dépendances
pip install -r requirements.txt

# 3. Configurer (optionnel — des valeurs par défaut existent)
cp .env.example .env   # puis éditer .env (voir section Configuration)
```

## Lancement

```bash
python run.py
# ou : uvicorn app.main:app --host 127.0.0.1 --port 8000
```

- Documentation interactive (Swagger) : http://127.0.0.1:8000/docs
- Documentation ReDoc : http://127.0.0.1:8000/redoc
- Santé de l'API : http://127.0.0.1:8000/api/sante

Avec Docker (fonctionne partout où Docker tourne) :

```bash
docker build -t transport-scolaire .
docker run -p 8000:8000 -v "$(pwd)/data:/app/data" transport-scolaire
```

Ou avec Docker Compose (API + Redis pour le temps réel multi-process) :

```bash
cp .env.example .env   # puis éditer .env
docker compose up --build
# Plusieurs processus derrière le même bus d'événements :
docker compose up --build --scale api=3   # + reverse proxy (nginx/traefik) devant le port 8000
```

## Configuration (variables d'environnement, fichier `.env`)

| Variable | Rôle | Défaut |
|---|---|---|
| `JWT_SECRET` | Secret de signature des jetons (**à changer impérativement**) | `changez-ce-secret-en-production` |
| `DATABASE_PATH` | Fichier SQLite | `./data/transport.db` |
| `ADMIN_EMAIL` / `ADMIN_PASSWORD` / `ADMIN_NOM` | Compte administrateur créé au 1er démarrage | `admin@ecole.fr` / `admin123` |
| `HOST` / `PORT` | Écoute (par défaut boucle locale uniquement) | `127.0.0.1` / `8000` |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_TLS`, `SMTP_USER`, `SMTP_PASSWORD`, `EMAIL_EXPEDITEUR` | Envoi réel des courriels | désactivé (mode journal) |
| `SMS_PROVIDER` | `log` (défaut), `twilio` ou `webhook` | `log` |
| `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM` | Envoi réel de SMS via Twilio | — |
| `SMS_WEBHOOK_URL` | Webhook générique recevant `{"to": ..., "message": ...}` en POST JSON | — |
| `LOG_NOTIFICATIONS` | Fichier où sont journalisées les alertes en mode `log` | `./logs/notifications.log` |
| `REDIS_URL` | Pub/sub Redis pour le temps réel multi-process (vide = mémoire) | vide |
| `OAUTH_GOOGLE_CLIENT_ID` / `OAUTH_GOOGLE_CLIENT_SECRET` / `OAUTH_GOOGLE_REDIRECT_URI` | Identifiants OAuth Google | vide (désactivé) |
| `OAUTH_ALLOWED_DOMAINS` | Domaines email autorisés en OAuth (séparés par `,`) | tous |

**Mode par défaut (sans SMTP ni SMS configurés)** : chaque alerte est écrite dans `logs/notifications.log`
et marquée `envoyee` — pratique pour le développement et les tests. En production, renseignez `SMTP_*`
et/ou `SMS_PROVIDER=twilio` + identifiants.

## Authentification

Deux rôles, jeton JWT en en-tête `Authorization: Bearer <token>` :

```
POST /api/auth/admin/connexion   {"email": "...", "mot_de_passe": "..."}   → rôle admin
POST /api/auth/parent/connexion  {"email": "...", "mot_de_passe": "..."}   → rôle parent
GET  /api/auth/moi                                                          → profil du jeton
```

Les routes `/api/parents`, `/api/eleves`, `/api/chauffeurs`, `/api/bus`, `/api/lignes`, `/api/inscriptions`,
`/api/paiements`, `/api/trajets`, `/api/alertes`, `/api/admin/*` exigent un jeton **admin**.
Les parents disposent d'un espace propre : `/api/parents/moi/profil`, `/api/parents/moi/eleves`,
`/api/parents/moi/inscriptions`, `/api/parents/moi/preferences`, `/api/alertes/mes-alertes`,
`/api/temps-reel/mes-trajets`.

## Principales routes

| Domaine | Routes (préfixe) |
|---|---|
| Parents | `GET/POST /api/parents`, `GET/PATCH/DELETE /api/parents/{id}`, `PUT /api/parents/{id}/preferences`, `GET /api/parents/{id}/eleves`, `GET /api/parents/{id}/inscriptions` |
| Élèves | `GET/POST /api/eleves`, `GET/PATCH/DELETE /api/eleves/{id}`, `GET /api/eleves/{id}/inscriptions`, `GET /api/eleves/{id}/evenements` |
| Chauffeurs | `GET/POST /api/chauffeurs`, `GET/PATCH/DELETE /api/chauffeurs/{id}`, `POST /api/chauffeurs/{id}/affecter-bus`, `GET /api/chauffeurs/{id}/bus`, `GET /api/chauffeurs/{id}/trajets` |
| Bus | `GET/POST /api/bus`, `GET/PATCH/DELETE /api/bus/{id}`, `POST /api/bus/{id}/affecter-chauffeur`, `GET /api/bus/{id}/trajets` |
| Lignes & arrêts | `GET/POST /api/lignes`, `GET/PATCH/DELETE /api/lignes/{id}`, `GET/POST /api/lignes/{id}/arrets`, `PATCH/DELETE /api/lignes/{id}/arrets/{arret_id}`, `GET /api/lignes/{id}/eleves` |
| Inscriptions | `GET/POST /api/inscriptions`, `GET/PATCH /api/inscriptions/{id}`, `POST /api/inscriptions/{id}/paiements`, `GET /api/inscriptions/{id}/paiements`, `GET /api/inscriptions/{id}/solde` |
| Paiements | `GET /api/paiements`, `GET /api/paiements/{id}`, `POST /api/paiements/{id}/annuler`, `GET /api/paiements/recapitulatif/journalier` |
| Trajets | `GET/POST /api/trajets`, `GET /api/trajets/en-cours`, `GET /api/trajets/{id}`, `POST /api/trajets/{id}/demarrer\|terminer\|annuler`, `POST /api/trajets/{id}/position`, `GET /api/trajets/{id}/position-actuelle`, `GET /api/trajets/{id}/positions`, `POST /api/trajets/{id}/evenements`, `GET /api/trajets/{id}/evenements`, `GET /api/trajets/{id}/suivi` |
| Alertes | `GET /api/alertes`, `GET /api/alertes/{id}`, `POST /api/alertes/test`, `POST /api/alertes/{id}/renvoyer`, `GET /api/alertes/mes-alertes` (parent) |
| Admin | `GET /api/admin/tableau-de-bord`, `GET/POST /api/auth/admins` |
| Temps réel | `GET /api/temps-reel/trajets` (admin), `GET /api/temps-reel/mes-trajets` (parent) — flux SSE |

## Scénario métier type

1. **Inscription** : créer le parent, l'élève (avec arrêt), puis l'inscription (`annee_scolaire`, `tarif`).
2. **Paiement** : `POST /api/inscriptions/{id}/paiements` — le statut passe automatiquement à
   `partiel` puis `paye` selon les sommes versées (`GET .../solde` donne le reste à payer).
3. **Planification** : créer la ligne + arrêts, le chauffeur, le bus (affectation bus ↔ chauffeur), puis le
   trajet (`POST /api/trajets`, type `maison_ecole` le matin, `ecole_maison` le soir).
4. **Exécution** : `POST /api/trajets/{id}/demarrer`, puis l'application chauffeur envoie
   `POST /api/trajets/{id}/position` {latitude, longitude, vitesse} régulièrement.
5. **Événements** : `POST /api/trajets/{id}/evenements` (`embarque` / `depose` / `absent`) → **alerte
   courriel et/ou SMS immédiate** au parent selon ses préférences, tracée dans `/api/alertes`.
6. **Suivi** : `GET /api/trajets/{id}/suivi` (position actuelle, élèves embarqués/déposés/a bord) et flux SSE
   pour la carte en direct.

Exemple de suivi :

```json
GET /api/trajets/1/suivi
{
  "trajet": {"id": 1, "statut": "en_cours", "bus_immatriculation": "AB-123-CD", ...},
  "position_actuelle": {"latitude": 48.8566, "longitude": 2.3522, "vitesse": 25.0, ...},
  "evenements": [{"type": "embarque", "eleve_id": 1, ...}],
  "eleves_embarques": 1, "eleves_deposes": 0, "eleves_a_bord": 1
}
```

## Temps réel (position du bus en direct)

Flux **SSE** (Server-Sent Events), consommation simple depuis navigateur ou mobile :

```
GET /api/temps-reel/trajets        (admin : tous les événements)
GET /api/temps-reel/mes-trajets    (parent : uniquement ses enfants)
```

Événements diffusés : `position` (GPS du bus), `trajet` (démarré/terminé/annulé), `evenement`
(embarqué/déposé/absent), `alerte` (notification envoyée), `heartbeat` (toutes les 15 s).
Exemple client (navigateur) :

```js
const source = new EventSource("/api/temps-reel/trajets", { headers: ... });
source.addEventListener("position", (e) => console.log("Bus :", JSON.parse(e.data)));
```

> Par défaut le hub est en mémoire (processus unique). Pour du **multi-process**, définissez
> `REDIS_URL=redis://<hote>:6379/0` : chaque processus publie sur le canal Redis `transport:evenements`
> et redistribue localement aux clients SSE connectés chez lui (voir `app/services/tracking.py`,
> `HubRedis`). Si Redis tombe, la publication bascule en repli local. Avec `docker compose`, Redis est
> déjà fourni et `REDIS_URL` est renseigné automatiquement.

## Authentification OAuth (Google)

En complément du login par mot de passe, les utilisateurs (admin et parents) peuvent se connecter avec
leur compte Google. L'email Google doit correspondre à un compte existant (admin ou parent actif) ;
sinon la connexion est refusée (403).

1. Créez des identifiants OAuth 2.0 sur <https://console.cloud.google.com/apis/credentials>
   (application web) et autorisez l'URI de redirection :
   `http://127.0.0.1:8000/api/auth/oauth/google/callback` (ou votre URL publique).
2. Renseignez dans `.env` : `OAUTH_GOOGLE_CLIENT_ID`, `OAUTH_GOOGLE_CLIENT_SECRET`,
   `OAUTH_GOOGLE_REDIRECT_URI`, et éventuellement `OAUTH_ALLOWED_DOMAINS=ecole.fr` pour restreindre
   les domaines autorisés.
3. Flux :
   - `GET /api/auth/oauth/google/autoriser` → retourne `{"url": ..., "state": ...}` (state signé anti-CSRF, valable 10 min) ;
   - redirigez le navigateur vers cette `url` ;
   - Google appelle `GET /api/auth/oauth/google/callback?code=...&state=...` → réponse `TokenReponse`
     (même format que `/api/auth/*/connexion`, rôle `admin` ou `parent` selon l'email).

## Alertes courriel & SMS

Chaque parent choisit ses canaux (`notif_email`, `notif_sms`) à la création ou via
`PUT /api/parents/{id}/preferences` (ou `PUT /api/parents/moi/preferences` côté parent).
À chaque événement de transport, une ligne `alertes` est créée par canal demandé, l'envoi est tenté,
et le résultat (`envoyee` / `echec` + erreur) est tracé. Les alertes en échec sont renvoyables :
`POST /api/alertes/{id}/renvoyer`. Test manuel : `POST /api/alertes/test`.

Fournisseurs SMS supportés : `log` (défaut), `twilio`, `webhook` (voir `.env.example`).

## Tests

```bash
pip install -r requirements.txt
python -m pytest tests/ -q
```

17 tests couvrent : authentification (mot de passe + OAuth Google avec fournisseur simulé), contrôle
d'accès par rôle, inscription → paiements → solde, affectation bus ↔ chauffeur, cycle complet d'un trajet
(démarrer → position → embarqué/déposé → alertes email + SMS → terminer), alertes vues par le parent,
tableau de bord, hub temps réel (mémoire + repli local du hub Redis).

## Structure du projet

```
school-transport-api/
├── app/
│   ├── main.py               # application FastAPI, montage des routeurs
│   ├── config.py             # paramètres (variables d'environnement)
│   ├── database.py           # SQLite, schéma, helpers
│   ├── security.py           # JWT, hash PBKDF2, gardes admin/parent
│   ├── schemas.py            # modèles de validation (Pydantic)
│   ├── services/
│   │   ├── notifications.py  # fournisseurs courriel (SMTP/journal) & SMS (log/Twilio/webhook), alertes tracées
│   │   ├── oauth.py          # flux OAuth Google (state signé, échange de code, mapping email → compte)
│   │   └── tracking.py       # hub temps réel (SSE) : mémoire ou Redis pub/sub (multi-process)
│   └── routers/              # auth, oauth, parents, eleves, chauffeurs, bus, lignes,
│                             # inscriptions, paiements, trajets, alertes, admin, temps_reel
├── sql/schema.sql            # schéma SQLite (FK, contraintes, index)
├── tests/                    # tests pytest (TestClient)
├── run.py                    # python run.py
├── requirements.txt
├── Dockerfile                # image durcie (non-root, healthcheck)
├── docker-compose.yml        # api + redis, scalable (--scale api=N)
├── .dockerignore
└── .env.example
```

## Sécurité

- Mots de passe : PBKDF2-SHA256, 200 000 itérations, sel aléatoire (jamais de mot de passe en clair, jamais
  renvoyé par l'API).
- Jetons JWT signés (HS256), durée limitée, rôles vérifiés à chaque requête.
- Contraintes d'intégrité en base (clés étrangères, `CHECK`), validations Pydantic en entrée.
- Par défaut l'écoute est en `127.0.0.1` ; derrière un reverse proxy en production, activez HTTPS
  (TLS) et restreignez `allow_origins` du CORS.
