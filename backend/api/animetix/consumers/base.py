import json
from typing import Optional

from adapters.persistence.django_cache_state_adapter import DjangoCacheStateAdapter
from channels.generic.websocket import AsyncWebsocketConsumer

from ..ws_auth import BEARER_SUBPROTOCOL

state_adapter = DjangoCacheStateAdapter()


class BaseConsumer(AsyncWebsocketConsumer):
    """
    Base class for Animetix consumers providing common utilities.
    """

    async def accept(self, subprotocol: Optional[str] = None) -> None:
        """Confirme le sous-protocole « bearer » quand le client l'a proposé
        (jeton Firebase, voir `ws_auth`) : un navigateur qui a proposé des
        sous-protocoles FERME la connexion si le serveur n'en renvoie aucun.
        Un sous-protocole explicite garde la main."""
        if subprotocol is None:
            offered = self.scope.get("subprotocols") or []
            if offered and offered[0] == BEARER_SUBPROTOCOL:
                subprotocol = BEARER_SUBPROTOCOL
        await super().accept(subprotocol=subprotocol)

    async def send_msg(self, event):
        """Standard handler for sending messages to the client."""
        await self.send(text_data=json.dumps(event["message"]))
