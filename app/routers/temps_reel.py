import asyncio
import json
import sqlite3

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from ..database import get_db
from ..security import exiger_admin, exiger_parent
from ..services.tracking import hub

router = APIRouter(prefix="/api/temps-reel", tags=["Temps réel (SSE)"])

DELAI_HEARTBEAT = 15


async def _flux(queue: asyncio.Queue, filtre=None):
    yield {"event": "bonjour", "data": json.dumps({"message": "Connecte au flux temps reel", "abonnes": hub.nombre_abonnes}, ensure_ascii=False)}
    try:
        while True:
            try:
                evt = await asyncio.wait_for(queue.get(), timeout=DELAI_HEARTBEAT)
            except asyncio.TimeoutError:
                yield {"event": "heartbeat", "data": "{}"}
                continue
            if filtre is not None and not filtre(evt):
                continue
            yield {"event": evt["event"], "data": json.dumps(evt["data"], ensure_ascii=False)}
    finally:
        await hub.desabonner(queue)


@router.get("/trajets")
async def flux_admin(admin: dict = Depends(exiger_admin)):
    """Flux SSE (admin) : positions des bus, trajets, événements et alertes en temps réel."""
    queue = await hub.abonner()
    return StreamingResponse(_flux(queue), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/mes-trajets")
async def flux_parent(
    db: sqlite3.Connection = Depends(get_db),
    parent: dict = Depends(exiger_parent),
):
    """Flux SSE (parent) : uniquement les événements concernant ses enfants."""
    eleve_ids = [r["id"] for r in db.execute("SELECT id FROM eleves WHERE parent_id = ?", (parent["id"],)).fetchall()]
    trajet_ids = {
        r["trajet_id"]
        for r in db.execute(
            "SELECT DISTINCT trajet_id FROM evenements_transport WHERE eleve_id IN (%s)"
            % (",".join("?" * len(eleve_ids)) or "NULL"),
            eleve_ids,
        ).fetchall()
    } if eleve_ids else set()

    def filtre(evt: dict) -> bool:
        data = evt.get("data") or {}
        if evt["event"] in ("evenement", "alerte"):
            return data.get("eleve_id") in eleve_ids
        if evt["event"] in ("position", "trajet"):
            trajet = data.get("trajet") or {}
            return data.get("trajet_id", trajet.get("id")) in trajet_ids
        return True

    queue = await hub.abonner()
    return StreamingResponse(_flux(queue, filtre), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
