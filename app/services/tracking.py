import asyncio
from typing import Any

TAILLE_FILE = 200


class HubTempsReel:
    """Diffusion en mémoire des événements (positions, trajets, alertes) vers les abonnés SSE."""

    def __init__(self) -> None:
        self._abonnes: set[asyncio.Queue] = set()

    async def abonner(self) -> asyncio.Queue:
        file: asyncio.Queue = asyncio.Queue(maxsize=TAILLE_FILE)
        self._abonnes.add(file)
        return file

    async def desabonner(self, file: asyncio.Queue) -> None:
        self._abonnes.discard(file)

    async def publier(self, evenement: str, donnees: dict[str, Any]) -> None:
        for file in list(self._abonnes):
            try:
                file.put_nowait({"event": evenement, "data": donnees})
            except asyncio.QueueFull:
                try:
                    file.get_nowait()
                    file.put_nowait({"event": evenement, "data": donnees})
                except (asyncio.QueueEmpty, asyncio.QueueFull):
                    pass

    @property
    def nombre_abonnes(self) -> int:
        return len(self._abonnes)


hub = HubTempsReel()
