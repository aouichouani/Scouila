import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .database import initialiser_db
from .routers import admin, alertes, auth, bus, chauffeurs, eleves, inscriptions, lignes, oauth, parents, paiements, temps_reel, trajets
from .services.tracking import hub


@asynccontextmanager
async def lifespan(app: FastAPI):
    initialiser_db()
    if hasattr(hub, "start"):  # hub Redis : abonnement pub/sub multi-process
        try:
            hub.start(asyncio.get_running_loop())
        except Exception:
            pass  # Redis indisponible : le hub bascule en repli local à la publication
    yield


app = FastAPI(
    title=settings.app_name,
    description=(
        "API multi-OS (Windows / macOS / Linux) de gestion du transport scolaire : parents, élèves, "
        "inscriptions et paiements, chauffeurs, bus, lignes et arrêts, trajets maison↔école, suivi GPS "
        "en temps réel (SSE) et alertes par courriel et SMS pour les parents."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for module in (auth, oauth, parents, eleves, chauffeurs, bus, lignes, inscriptions, paiements, trajets, alertes, admin, temps_reel):
    app.include_router(module.router)


@app.get("/", tags=["Général"])
def racine():
    return {
        "application": settings.app_name,
        "version": "1.0.0",
        "documentation": "/docs",
        "documentation_alt": "/redoc",
        "sante": "/api/sante",
    }


@app.get("/api/sante", tags=["Général"])
def sante():
    return {"statut": "ok"}
