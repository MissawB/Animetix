"""Sketchix : tout le monde redessine le même personnage, chrono serveur, note
CCIP par la vue REST (`api/games/sketchix.py`).

Un seul écrivain pour le document salon : ce consumer. Les notes (vue REST)
et les vignettes (ici) vivent dans des clés par joueur — voir
`core.domain.services.sketchix_room`."""

import asyncio
import json
import random
import time
from urllib.parse import parse_qs

from animetix_project.logging_config import get_logger
from asgiref.sync import sync_to_async
from core.domain.services import sketchix_room as sr

from ..containers import get_container
from .base import BaseConsumer, state_adapter

logger = get_logger("animetix." + __name__)


def now() -> float:  # indirection : les tests figent l'horloge
    return time.time()


class SketchixConsumer(BaseConsumer):
    # ── persistance ────────────────────────────────────────────────────────
    async def get_room(self):
        return await state_adapter.get_state(sr.room_key(self.room_code))

    async def save_room(self, room):
        await state_adapter.set_state(
            sr.room_key(self.room_code), room, timeout=sr.ROOM_TTL
        )

    async def load_submissions(self, room):
        """Agrège les clés statut/vignette de la manche courante pour les
        joueurs présents. Un joueur sans clé de statut est `pending`."""
        rnd = room.get("round")
        if not rnd:
            return {}
        cids = list(room["players"])
        idx = rnd["index"]
        statuses = await asyncio.gather(
            *(
                state_adapter.get_state(sr.status_key(self.room_code, idx, c))
                for c in cids
            )
        )
        thumbs = await asyncio.gather(
            *(
                state_adapter.get_state(sr.thumb_key(self.room_code, idx, c))
                for c in cids
            )
        )
        out = {}
        for cid, st, th in zip(cids, statuses, thumbs, strict=True):
            entry = dict(
                st
                or {
                    "status": "pending",
                    "score": None,
                    "raw": None,
                    "recognized_rank": None,
                }
            )
            entry["thumbnail"] = th
            out[cid] = entry
        return out

    # ── cycle de vie ───────────────────────────────────────────────────────
    async def connect(self):
        # Même plafond que la vue REST (`[:8]`) : clés cache et groupe dérivent
        # du même code, sinon un code long donnerait deux salons.
        self.room_code = self.scope["url_route"]["kwargs"]["room_code"].upper()[:8]
        self.room_group_name = sr.group_name(self.room_code)
        qs = parse_qs(self.scope.get("query_string", b"").decode())
        self.cid = (qs.get("cid", [None])[0] or self.channel_name)[:64]
        user = self.scope.get("user")
        user_id = (
            user.id
            if user is not None and getattr(user, "is_authenticated", False)
            else None
        )
        self._wake_task = None  # filet du chrono, arme par start_round/_wake_at

        room = await self.get_room() or sr.fresh_room()
        await self.channel_layer.group_add(self.room_group_name, self.channel_name)
        if self.cid in room["players"]:
            room["players"][self.cid]["channel"] = self.channel_name
            room["players"][self.cid]["user_id"] = user_id
        else:
            room["players"][self.cid] = {
                "name": f"Fan #{random.randint(100, 999)}",
                "channel": self.channel_name,
                "user_id": user_id,
                "total_score": 0,
            }
        if not room["host"] or room["host"] not in room["players"]:
            room["host"] = self.cid
        await self.save_room(room)
        # Le filet du chrono meurt avec le consumer qui l'a armé (celui de
        # l'hôte au `start_round`) : chaque arrivée — refresh de l'hôte,
        # joueur tardif — en réarme un sur l'échéance courante.
        wake = sr.next_wake(room, now())
        if wake is not None:
            self._arm_wake(wake)
        await self.accept()
        await self.broadcast_state()

    async def disconnect(self, close_code):
        task = getattr(self, "_wake_task", None)
        if task and not task.done():
            task.cancel()
        await self.channel_layer.group_discard(self.room_group_name, self.channel_name)
        room = await self.get_room()
        if not room:
            return
        player = room["players"].get(self.cid)
        if player and player.get("channel") == self.channel_name:
            del room["players"][self.cid]
            if not room["players"]:
                await state_adapter.delete_state(sr.room_key(self.room_code))
                return
            if room["host"] == self.cid:
                room["host"] = next(iter(room["players"]))
            # Un `pending` qui s'en va ne retient plus la manche : le chrono
            # ne regarde que les joueurs présents.
            subs = await self.load_submissions(room)
            sr.advance_clock(room, subs, now())
            await self.save_room(room)
            await self.broadcast_state()

    # ── actions ────────────────────────────────────────────────────────────
    async def receive(self, text_data):
        data = json.loads(text_data)
        action = data.get("action")
        room = await self.get_room()
        if not room or self.cid not in room["players"]:
            return
        me = room["players"][self.cid]
        is_host = self.cid == room["host"]
        t = now()

        # Le temps d'abord : toute action peut constater qu'un chrono est tombé.
        subs = await self.load_submissions(room)
        sr.advance_clock(room, subs, t)

        if action == "set_player":
            me["name"] = (data.get("name") or me["name"])[:20]
        elif action == "set_settings" and is_host and room["state"] == "lobby":
            room["settings"] = sr.normalize_settings(data, room["settings"])
        elif (
            action == "start_round"
            and is_host
            and room["state"] in ("lobby", "results")
        ):
            await self.start_round(room, t)
        elif action == "thumbnail":
            await self.store_thumbnail(room, data, t)
        elif action == "submit_guest":
            if await self.store_thumbnail(room, data, t):
                key = sr.status_key(self.room_code, room["round"]["index"], self.cid)
                if not await state_adapter.get_state(key):
                    await state_adapter.set_state(
                        key,
                        {
                            "status": "guest",
                            "score": None,
                            "raw": None,
                            "recognized_rank": None,
                        },
                        timeout=sr.ROOM_TTL,
                    )
                subs = await self.load_submissions(room)
                sr.advance_clock(room, subs, t)
        elif action == "chat":
            text = (data.get("message") or "").strip()[:120]
            if text:
                room["messages"].append({"user": me["name"], "text": text})
                room["messages"] = room["messages"][-100:]
        elif action == "back_to_lobby" and is_host:
            room.update({"state": "lobby", "round": None, "history": []})
            for p in room["players"].values():
                p["total_score"] = 0
        elif action in ("tick", "sync_state"):
            pass
        else:
            return

        await self.save_room(room)
        await self.broadcast_state()

    async def store_thumbnail(self, room, data, t) -> bool:
        if not sr.accepts_submission(room, t):
            return False
        thumb = data.get("thumbnail")
        # La vignette est rendue telle quelle dans un <img> chez tous les
        # joueurs : seule une data-URL JPEG produite par le canvas est admise.
        if (
            not isinstance(thumb, str)
            or not thumb.startswith(sr.THUMBNAIL_PREFIX)
            or len(thumb) > sr.THUMBNAIL_MAX_BYTES
        ):
            return False
        idx = room["round"]["index"]
        # Un dessin déjà noté est figé : sa vignette ne se remplace plus.
        existing = await state_adapter.get_state(
            sr.status_key(self.room_code, idx, self.cid)
        )
        if existing and existing.get("status") == "scored":
            return False
        await state_adapter.set_state(
            sr.thumb_key(self.room_code, idx, self.cid),
            thumb,
            timeout=sr.ROOM_TTL,
        )
        return True

    # ── manche ─────────────────────────────────────────────────────────────
    async def start_round(self, room, t):
        played = {h["character"]["title"] for h in room["history"]}
        character = await sync_to_async(self._pick_character)(
            room["settings"]["difficulty"], played
        )
        if not character:
            return
        index = (room["round"]["index"] + 1) if room["round"] else 1
        room["round"] = sr.new_round(
            index, character, t, room["settings"]["round_seconds"]
        )
        room["state"] = "drawing"
        self._arm_wake(room["round"]["ends_at"])

    def _pick_character(self, difficulty, played):
        """Sync (catalogue) — appelé via sync_to_async."""
        limit = sr.DIFFICULTY_LIMITS.get(difficulty, sr.DIFFICULTY_LIMITS["Normal"])
        catalog = get_container().core.catalog_service()
        try:
            items = (catalog.load_data("Character") or {}).get("db", []) or []
        except Exception:
            items = []
        pool = []
        for it in items[:limit]:
            title = it.get("title") or it.get("name")
            if (
                not title
                or not it.get("image")
                or it.get("id") is None
                or title in played
            ):
                continue
            pool.append(
                {"title": title, "image": it["image"], "external_id": str(it["id"])}
            )
        return random.choice(pool) if pool else None

    def _arm_wake(self, when):
        """Programme (ou reprogramme) le filet du chrono, en gardant une
        référence forte : une tâche asyncio sans référence peut être ramassée
        par le GC avant de se terminer."""
        task = getattr(self, "_wake_task", None)
        if task and not task.done():
            task.cancel()
        self._wake_task = asyncio.create_task(self._wake_at(when))

    async def _wake_at(self, when):
        """Filet du chrono côté serveur : pousse la transition même si aucun
        client n'envoie `tick`. Perdu si le pod redémarre — `tick` et la vue
        REST couvrent ce cas (advance_clock à chaque action). Une erreur
        transitoire (cache indisponible, etc.) ne doit pas remonter jusqu'à
        planter la tâche en silence : on la journalise et on abandonne ce
        réveil-ci plutôt que de casser le filet pour la manche entière."""
        await asyncio.sleep(max(0.0, when - now()))
        try:
            room = await self.get_room()
            if not room:
                return
            t = now()
            subs = await self.load_submissions(room)
            if sr.advance_clock(room, subs, t):
                await self.save_room(room)
                await self.broadcast_state()
            # Toujours en `scoring` (un slot en vol retient la manche) : le
            # prochain réveil est l'échéance suivante — 20 s puis le plafond
            # dur — jamais un instant déjà passé.
            wake = sr.next_wake(room, t)
            if wake is not None:
                self._arm_wake(wake)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.warning(f"Sketchix : réveil du chrono échoué ({e})")

    # ── diffusion ──────────────────────────────────────────────────────────
    async def refresh_state(self, event):
        """Handler de groupe : la vue REST l'envoie après avoir écrit une note.
        Un seul consumer (l'hôte) rediffuse pour éviter N copies du même état
        (un handler par joueur reçoit l'événement de groupe)."""
        room = await self.get_room()
        if room and room["host"] != self.cid:
            return
        if room:
            subs = await self.load_submissions(room)
            if sr.advance_clock(room, subs, now()):
                await self.save_room(room)
        await self.broadcast_state()

    async def broadcast_state(self):
        room = await self.get_room()
        if not room:
            return
        subs = await self.load_submissions(room)
        public = sr.public_state(room, subs, now())
        for cid, p in room["players"].items():
            await self.channel_layer.send(
                p["channel"],
                {
                    "type": "send_msg",
                    "message": {"type": "state", "room": public, "my_id": cid},
                },
            )
