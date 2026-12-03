import asyncio
import json
import threading
from typing import Any, Optional

from ..config import settings

TAILLE_FILE = 200
CANAL_REDIS = "transport:evenements"


class HubTempsReel:
    """Diffusion en mémoire (processus unique) des événements vers les abonnés SSE."""

    def __init__(self) -> None:
        self._abonnes: set[asyncio.Queue] = set()

    async def abonner(self) -> asyncio.Queue:
        file: asyncio.Queue = asyncio.Queue(maxsize=TAILLE_FILE)
        self._abonnes.add(file)
        return file

    async def desabonner(self, file: asyncio.Queue) -> None:
        self._abonnes.discard(file)

    @staticmethod
    def _mettre(file: asyncio.Queue, evt: dict) -> None:
        try:
            file.put_nowait(evt)
        except asyncio.QueueFull:
            try:
                file.get_nowait()
                file.put_nowait(evt)
            except (asyncio.QueueEmpty, asyncio.QueueFull):
                pass

    def _distribuer_local(self, evt: dict) -> None:
        for file in list(self._abonnes):
            self._mettre(file, evt)

    async def publier(self, evenement: str, donnees: dict[str, Any]) -> None:
        self._distribuer_local({"event": evenement, "data": donnees})

    @property
    def nombre_abonnes(self) -> int:
        return len(self._abonnes)


class HubRedis(HubTempsReel):
    """Hub multi-process : les événements sont publiés sur un canal Redis pub/sub ;
    chaque processus abonné les redistribue localement à ses clients SSE.
    Si Redis est indisponible à la publication, repli sur la diffusion locale."""

    def __init__(self, url: str, client=None) -> None:
        super().__init__()
        self._url = url
        self._client = client
        self._pubsub = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._thread: Optional[threading.Thread] = None

    @property
    def client(self):
        if self._client is None:
            import redis  # import paresseux : dépendance inutile sans REDIS_URL

            self._client = redis.Redis.from_url(self._url, decode_responses=True)
        return self._client

    def start(self, loop: asyncio.AbstractEventLoop) -> None:
        """Abonne le canal Redis et lance le thread d'écoute (appelé au démarrage de l'app)."""
        self._loop = loop
        self._pubsub = self.client.pubsub(ignore_subscribe_messages=True)
        self._pubsub.subscribe(CANAL_REDIS)
        self._thread = threading.Thread(target=self._ecouter_redis, daemon=True, name="redis-pubsub")
        self._thread.start()

    def _ecouter_redis(self) -> None:
        try:
            for message in self._pubsub.listen():
                if message.get("type") != "message":
                    continue
                try:
                    evt = json.loads(message["data"])
                except (ValueError, TypeError):
                    continue
                loop = self._loop
                if loop is None or loop.is_closed():
                    continue
                for file in list(self._abonnes):
                    loop.call_soon_threadsafe(self._mettre, file, evt)
        except Exception:
            pass  # Redis coupé : les prochaines publications basculeront en repli local

    async def publier(self, evenement: str, donnees: dict[str, Any]) -> None:
        evt = {"event": evenement, "data": donnees}
        try:
            self.client.publish(CANAL_REDIS, json.dumps(evt, ensure_ascii=False))
        except Exception:
            self._distribuer_local(evt)


def fabriquer_hub() -> HubTempsReel:
    if settings.redis_url:
        return HubRedis(settings.redis_url)
    return HubTempsReel()


hub = fabriquer_hub()
