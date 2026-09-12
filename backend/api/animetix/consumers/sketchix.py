"""Sketchix : tout le monde redessine le même sujet (personnage, jaquette ou
case de manga selon `settings.style`), chrono serveur, note CCIP/CLIP par la
vue REST (`api/games/sketchix.py`) en mode IA, vote des joueurs en mode libre.

Un seul écrivain pour le document salon : ce consumer. Les notes (vue REST),
les vignettes et les votes (ici) vivent dans des clés par joueur — voir
`core.domain.services.sketchix_room`."""

import asyncio
import json
import random
import time
from typing import Any, Dict, Optional, Set
from urllib.parse import parse_qs

from animetix_project.logging_config import get_logger
from asgiref.sync import sync_to_async
from core.domain.services import sketchix_room as sr
from core.domain.services.sketchix_filters import apply_hardcore, to_data_url
from core.domain.services.sketchix_scoring import is_calibrated
from core.utils.security import safe_http_request
from django.core.files.storage import default_storage
from rest_framework.exceptions import AuthenticationFailed

from ..auth import GoogleIdentityAuthentication
from ..containers import get_container
from ..models import SketchixSubject
from .base import BaseConsumer, state_adapter

logger = get_logger("animetix." + __name__)

HARDCORE_FALLBACK_TEXT = "Hardcore indisponible pour ce sujet, manche normale."
EMPTY_POOL_TEXT = "Aucun sujet disponible pour ce style."
# Une image de catalogue pèse quelques centaines de Ko ; au-delà de 5 Mo ce
# n'est pas une image de référence mais une réponse à ne pas charger en RAM
# (PIL ouvrirait n'importe quoi de gros).
FETCH_MAX_BYTES = 5_000_000


def now() -> float:  # indirection : les tests figent l'horloge
    return time.time()


def fetch_bytes(url: str) -> bytes:
    """Octets d'une image du catalogue (URL publique). Indirection : les tests
    la remplacent, et `safe_http_request` refuse les hôtes internes. Un statut
    non-2xx (page 404 en HTML) ou un corps trop lourd lèvent : l'appelant
    (`_harden`) retombe alors sur une manche normale."""
    response = safe_http_request("GET", url, timeout=15)
    response.raise_for_status()
    declared = response.headers.get("Content-Length")
    if declared and declared.isdigit() and int(declared) > FETCH_MAX_BYTES:
        raise ValueError(f"image trop lourde ({declared} octets)")
    content = response.content
    if len(content) > FETCH_MAX_BYTES:
        raise ValueError(f"image trop lourde ({len(content)} octets)")
    return content


def read_storage(name: str) -> bytes:
    """Octets d'un fichier du storage par défaut (case manga, bucket privé en
    prod) : on lit par `image_ref`, jamais par l'URL signée."""
    with default_storage.open(name, "rb") as f:
        return f.read()


def verify_firebase_token(token: str) -> Optional[int]:
    """Identifiant de l'utilisateur derrière un jeton Firebase, ou None.

    L'app s'authentifie par jeton Bearer sur chaque requête et n'ouvre JAMAIS
    de session Django : côté WebSocket, `scope["user"]` est anonyme pour tout
    le monde, et la vue de score refuserait (403) chaque joueur connecté. Le
    client envoie donc son jeton dans une trame `claim` (jamais dans l'URL,
    qui finit dans les journaux d'accès) et le consumer réutilise le
    vérificateur DRF — même recette que le consumer speech-to-speech."""

    class _Req:
        META = {"HTTP_AUTHORIZATION": f"Bearer {token}"}

    try:
        result = GoogleIdentityAuthentication().authenticate(_Req())
    except AuthenticationFailed:
        return None
    return result[0].id if result else None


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
        epoch, idx = sr.epoch_of(room), rnd["index"]
        statuses = await asyncio.gather(
            *(
                state_adapter.get_state(sr.status_key(self.room_code, epoch, idx, c))
                for c in cids
            )
        )
        thumbs = await asyncio.gather(
            *(
                state_adapter.get_state(sr.thumb_key(self.room_code, epoch, idx, c))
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

    async def load_votes(self, room) -> Dict[str, str]:
        """`{votant: voté}` de la manche courante, joueurs présents seulement.
        Une clé par votant (un écrivain par clé, comme les statuts)."""
        rnd = room.get("round")
        if not rnd:
            return {}
        cids = list(room["players"])
        epoch, idx = sr.epoch_of(room), rnd["index"]
        voted = await asyncio.gather(
            *(
                state_adapter.get_state(sr.vote_key(self.room_code, epoch, idx, c))
                for c in cids
            )
        )
        return {cid: v for cid, v in zip(cids, voted, strict=True) if v}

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
            # Un `pending` (ou un votant manquant) qui s'en va ne retient plus
            # la manche : le chrono ne regarde que les joueurs présents.
            subs = await self.load_submissions(room)
            votes = await self.load_votes(room)
            sr.advance_clock(room, subs, now(), votes)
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
        votes = await self.load_votes(room)
        sr.advance_clock(room, subs, t, votes)

        if action == "set_player":
            me["name"] = (data.get("name") or me["name"])[:20]
        elif action == "claim":
            # Lien cid ↔ utilisateur par jeton Firebase (voir
            # `verify_firebase_token`) : c'est ce que la vue de score compare
            # à `request.user.id`. Un jeton invalide ne change rien.
            token = data.get("token")
            if isinstance(token, str) and token:
                user_id = await sync_to_async(verify_firebase_token)(token)
                if user_id is not None:
                    me["user_id"] = user_id
        elif action == "set_settings" and is_host and room["state"] == "lobby":
            room["settings"] = self._coerce_mode(
                sr.normalize_settings(data, room["settings"])
            )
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
                key = sr.status_key(
                    self.room_code, sr.epoch_of(room), room["round"]["index"], self.cid
                )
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
                sr.advance_clock(room, subs, t, votes)
        elif action == "vote":
            # Un vote par joueur et par manche, dans SA clé : le salon n'est
            # pas touché ici, seul `advance_clock` peut le faire basculer
            # (dernier votant → résultats). Refusé hors fenêtre de vote, pour
            # soi, pour un absent, ou si ce joueur a déjà voté.
            target = data.get("cid")
            if (
                sr.accepts_vote(room, t)
                and isinstance(target, str)
                and target in room["players"]
                and target != self.cid
                and self.cid not in votes
            ):
                await state_adapter.set_state(
                    sr.vote_key(
                        self.room_code,
                        sr.epoch_of(room),
                        room["round"]["index"],
                        self.cid,
                    ),
                    target,
                    timeout=sr.ROOM_TTL,
                )
                votes = await self.load_votes(room)
                sr.advance_clock(room, subs, t, votes)
        elif action == "chat":
            text = (data.get("message") or "").strip()[:120]
            if text:
                room["messages"].append({"user": me["name"], "text": text})
                room["messages"] = room["messages"][-100:]
        elif action == "back_to_lobby" and is_host:
            # L'époque avance : les clés statut/vignette/vote de la partie
            # qui s'achève ne sont plus jamais relues par la suivante.
            sr.back_to_lobby(room)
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
        epoch, idx = sr.epoch_of(room), room["round"]["index"]
        # Un dessin déjà noté est figé : sa vignette ne se remplace plus.
        existing = await state_adapter.get_state(
            sr.status_key(self.room_code, epoch, idx, self.cid)
        )
        if existing and existing.get("status") == "scored":
            return False
        await state_adapter.set_state(
            sr.thumb_key(self.room_code, epoch, idx, self.cid),
            thumb,
            timeout=sr.ROOM_TTL,
        )
        return True

    @staticmethod
    def _coerce_mode(settings: Dict[str, Any]) -> Dict[str, Any]:
        """Couplage côté serveur (spec §5) : « IA » sur un style sans bornes
        mesurées n'existe pas — la vue de score refuserait chaque dessin en
        409. Le front grise déjà le bouton ; ici on ferme la porte à un
        client qui l'ignorerait."""
        if settings.get("mode") == "ai" and not is_calibrated(
            settings.get("style", "character")
        ):
            return {**settings, "mode": "free"}
        return settings

    # ── manche ─────────────────────────────────────────────────────────────
    async def start_round(self, room, t):
        # Le mode est recontrôlé au départ de chaque manche : la table des
        # bornes peut avoir changé depuis le lobby, et un salon v1 en cache
        # n'est jamais passé par `set_settings`.
        room["settings"] = self._coerce_mode(room["settings"])
        settings = room["settings"]
        played = {h["subject"]["title"] for h in room["history"]}
        subject = await sync_to_async(self._pick_subject)(
            settings.get("style", "character"), settings["difficulty"], played
        )
        if not subject:
            # Pool vide (style manga jamais ingéré, catalogue muet) : le salon
            # reste où il est, mais il le SAIT — un bouton qui ne fait rien
            # sans un mot est un bug aux yeux de l'hôte.
            self._system_message(room, EMPTY_POOL_TEXT)
            return
        index = (room["round"]["index"] + 1) if room["round"] else 1
        if settings.get("hardcore"):
            # Graine salon:manche : tous voient la même image, et la manche
            # se rejoue à l'identique.
            subject = await sync_to_async(self._harden)(
                subject, f"{self.room_code}:{index}"
            )
            if "filters" not in subject:
                # Original illisible : la manche part sans hardcore, et le
                # salon le sait — jamais une manche vide.
                self._system_message(room, HARDCORE_FALLBACK_TEXT)
        # Le chrono part quand le sujet est PRÊT : le `t` reçu par `receive`
        # précède le tirage et le durcissement (téléchargement jusqu'à 15 s +
        # PIL), et une manche datée d'avant serait déjà entamée.
        t = now()
        room["round"] = sr.new_round(index, subject, t, settings["round_seconds"])
        room["state"] = "drawing"
        self._arm_wake(room["round"]["ends_at"])

    @staticmethod
    def _system_message(room, text: str) -> None:
        room["messages"].append({"user": "système", "text": text})
        room["messages"] = room["messages"][-100:]

    def _pick_subject(
        self, style: str, difficulty: str, played: Set[str]
    ) -> Optional[Dict[str, Any]]:
        """Sync (catalogue ou base) — appelé via sync_to_async. Le sujet porte
        son `kind` : la vue REST s'en sert pour choisir l'encodeur de la note.
        Les titres déjà joués dans le salon sont exclus."""
        limit = sr.DIFFICULTY_LIMITS.get(difficulty, sr.DIFFICULTY_LIMITS["Normal"])
        if style == "manga":
            candidates = list(SketchixSubject.pool("manga", limit, played))
            if not candidates:
                return None
            s = random.choice(candidates)
            return {
                "kind": "manga",
                "title": s.title,
                "external_id": s.external_id,
                "image": s.image.url,  # URL signée par le storage (bucket privé)
                "image_ref": s.image.name,  # pour relire les octets côté serveur
                "caption": s.caption,
            }
        # character (v1) et poster partagent les règles du catalogue : un
        # titre, une image, un id, et un rang sous la borne de difficulté.
        table, kind = (
            ("Anime", "poster") if style == "poster" else ("Character", "character")
        )
        catalog = get_container().core.catalog_service()
        try:
            items = (catalog.load_data(table) or {}).get("db", []) or []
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
                {
                    "kind": kind,
                    "title": title,
                    "image": it["image"],
                    "external_id": str(it["id"]),
                }
            )
        return random.choice(pool) if pool else None

    def _harden(self, subject: Dict[str, Any], seed: str) -> Dict[str, Any]:
        """Sync (réseau/storage + PIL) — appelé via sync_to_async. Rend le
        sujet avec `image` = data-URL JPEG filtrée, `original_image` = l'URL
        d'origine (masquée par `public_state` hors résultats) et `filters`.
        Toute erreur (URL morte, image corrompue, storage absent) rend le
        sujet INCHANGÉ : l'appelant reconnaît le repli à l'absence de
        `filters`."""
        try:
            if subject.get("image_ref"):
                raw = read_storage(subject["image_ref"])
            else:
                raw = fetch_bytes(subject["image"])
            res = apply_hardcore(raw, seed)
        except Exception as e:
            logger.warning(
                f"Sketchix : hardcore impossible pour {subject.get('title')!r} ({e})"
            )
            return subject
        return {
            **subject,
            "image": to_data_url(res),
            "original_image": subject["image"],
            "filters": list(res.filters),
        }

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
            votes = await self.load_votes(room)
            if sr.advance_clock(room, subs, t, votes):
                await self.save_room(room)
                await self.broadcast_state()
            # Toujours en `scoring` (un slot en vol retient la manche) : le
            # prochain réveil est l'échéance suivante — 20 s puis le plafond
            # dur — jamais un instant déjà passé. En `voting`, c'est
            # `voting_until`.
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
            votes = await self.load_votes(room)
            if sr.advance_clock(room, subs, now(), votes):
                await self.save_room(room)
        await self.broadcast_state()

    async def broadcast_state(self):
        room = await self.get_room()
        if not room:
            return
        subs = await self.load_submissions(room)
        votes = await self.load_votes(room)
        # L'état public ne porte que les DÉCOMPTES de votes ; chacun ne voit
        # que son propre bulletin (`my_vote`), jamais celui des autres.
        public = sr.public_state(room, subs, now(), votes)
        for cid, p in room["players"].items():
            await self.channel_layer.send(
                p["channel"],
                {
                    "type": "send_msg",
                    "message": {
                        "type": "state",
                        "room": public,
                        "my_id": cid,
                        "my_vote": votes.get(cid),
                    },
                },
            )
