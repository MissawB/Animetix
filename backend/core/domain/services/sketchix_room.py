"""Sketchix — les règles du salon, sans I/O.

Le document salon a UN écrivain (le consumer). Les notes et les vignettes
vivent dans des clés séparées par (salon, manche, joueur) : tous les joueurs
soumettent au même instant, et un lecture-modification-écriture du salon
depuis la vue REST perdrait des notes. Ce module reçoit les soumissions déjà
agrégées et ne connaît ni le cache ni le channel layer.
"""

from typing import Any, Dict, Optional

ROOM_TTL = 3600
DIFFICULTY_LIMITS = {"Easy": 150, "Normal": 450, "Hard": 1200}
ROUND_SECONDS = (30, 60, 90, 120)
MAX_ROUNDS = 5
GRACE_SECONDS = 5
SCORING_SECONDS = 20
# Un brain froid (L4 scale-to-zero) peut dépasser 20 s : un dessin dont la
# notation est EN VOL retient la manche jusqu'à ce plafond dur, jamais au-delà.
SCORING_HARD_CAP_SECONDS = 90
THUMBNAIL_MAX_BYTES = 10_000
THUMBNAIL_PREFIX = "data:image/jpeg;base64,"
TERMINAL = frozenset({"scored", "guest", "failed"})
MODES = ("ai", "free")
STYLES = ("character", "manga", "poster")
# Fenêtre de vote en mode libre : assez courte pour ne pas traîner, assez
# longue pour qu'un petit groupe ait le temps de regarder les vignettes.
VOTING_SECONDS = 30
DEFAULT_SETTINGS: Dict[str, Any] = {
    "difficulty": "Normal",
    "round_seconds": 60,
    "rounds": 3,
    "mode": "ai",
    "style": "character",
    "hardcore": False,
}


def room_key(code: str) -> str:
    return f"sketchix_room_{code.upper()}"


def group_name(code: str) -> str:
    return f"sketchix_{code.upper()}"


# Les clés par joueur portent l'ÉPOQUE du salon (numéro de partie) en plus
# de l'index de manche : `back_to_lobby` remet `round` à zéro, et sans elle la
# manche 1 de la partie suivante relirait les statuts, vignettes et votes de
# la manche 1 précédente (TTL 3600 s) — manche close à l'instant, « déjà
# noté » partout, vote impossible.
def status_key(code: str, epoch: int, index: int, cid: str) -> str:
    return f"sketchix_status_{code.upper()}_{epoch}_{index}_{cid}"


def thumb_key(code: str, epoch: int, index: int, cid: str) -> str:
    return f"sketchix_thumb_{code.upper()}_{epoch}_{index}_{cid}"


def vote_key(code: str, epoch: int, index: int, voter_cid: str) -> str:
    return f"sketchix_vote_{code.upper()}_{epoch}_{index}_{voter_cid}"


def fresh_room() -> Dict[str, Any]:
    return {
        "host": None,
        "players": {},
        "state": "lobby",
        "settings": dict(DEFAULT_SETTINGS),
        "round": None,
        "history": [],
        "messages": [],
        "epoch": 0,
    }


def epoch_of(room: Dict[str, Any]) -> int:
    """Un salon v1 encore en cache n'a pas d'`epoch` : il vaut 0."""
    return int(room.get("epoch", 0))


def back_to_lobby(room: Dict[str, Any]) -> None:
    """Nouvelle partie dans le même salon : l'époque avance pour que les clés
    par joueur de la partie précédente ne soient plus jamais relues."""
    room.update(
        {"state": "lobby", "round": None, "history": [], "epoch": epoch_of(room) + 1}
    )
    for p in room["players"].values():
        p["total_score"] = 0


def normalize_settings(raw: Dict[str, Any], current: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(current)
    # difficulty: if key missing, keep current; if present but invalid, use default
    if "difficulty" in raw:
        d = raw["difficulty"]
        out["difficulty"] = (
            d if d in DIFFICULTY_LIMITS else DEFAULT_SETTINGS["difficulty"]
        )
    # round_seconds: if key missing, keep current; if present but invalid, use default
    if "round_seconds" in raw:
        try:
            secs = int(raw["round_seconds"])
        except (TypeError, ValueError):
            secs = DEFAULT_SETTINGS["round_seconds"]
        out["round_seconds"] = (
            secs if secs in ROUND_SECONDS else DEFAULT_SETTINGS["round_seconds"]
        )
    # rounds: if key missing, keep current; if present but invalid, use default
    if "rounds" in raw:
        try:
            rounds = int(raw["rounds"])
        except (TypeError, ValueError):
            rounds = DEFAULT_SETTINGS["rounds"]
        out["rounds"] = (
            rounds if 1 <= rounds <= MAX_ROUNDS else DEFAULT_SETTINGS["rounds"]
        )
    # mode / style / hardcore : mêmes règles — clé absente = on garde
    # l'actuel, valeur invalide = on retombe sur le défaut.
    if "mode" in raw:
        out["mode"] = raw["mode"] if raw["mode"] in MODES else DEFAULT_SETTINGS["mode"]
    if "style" in raw:
        out["style"] = (
            raw["style"] if raw["style"] in STYLES else DEFAULT_SETTINGS["style"]
        )
    if "hardcore" in raw:
        out["hardcore"] = raw["hardcore"] is True
    return out


def new_round(
    index: int, subject: Dict[str, Any], now: float, round_seconds: int
) -> Dict[str, Any]:
    """`subject` généralise l'ancien `character` : un personnage, une planche
    manga ou une jaquette selon le style choisi (Tâches 5-6)."""
    return {
        "index": index,
        "subject": subject,
        "started_at": now,
        "ends_at": now + round_seconds,
        "scoring_since": None,
        "voting_until": None,
    }


def accepts_submission(room: Dict[str, Any], now: float) -> bool:
    rnd = room.get("round")
    if not rnd:
        return False
    # Borne haute absolue, même sur un état périmé (réveil perdu, pod
    # redémarré) : au-delà du plafond dur, plus rien n'est accepté.
    if now > rnd["ends_at"] + GRACE_SECONDS + SCORING_HARD_CAP_SECONDS:
        return False
    if room["state"] == "scoring":
        return True
    return room["state"] == "drawing" and now >= rnd["ends_at"] - GRACE_SECONDS


def accepts_vote(room: Dict[str, Any], now: float) -> bool:
    rnd = room.get("round")
    return bool(
        rnd
        and room["state"] == "voting"
        and rnd.get("voting_until") is not None
        and now <= rnd["voting_until"]
    )


def _everyone_voted(room: Dict[str, Any], votes: Dict[str, str]) -> bool:
    return all(cid in votes for cid in room["players"])


def _all_terminal(room: Dict[str, Any], submissions: Dict[str, Any]) -> bool:
    return all(
        submissions.get(cid, {}).get("status") in TERMINAL for cid in room["players"]
    )


def is_in_flight(sub: Optional[Dict[str, Any]]) -> bool:
    """Une notation partie vers le brain mais pas encore revenue : la vue
    REST pose `pending` + `inflight_since` AVANT l'inférence. Un `pending`
    sans `inflight_since` est un joueur qui n'a rien envoyé."""
    return bool(
        sub and sub.get("status") == "pending" and sub.get("inflight_since") is not None
    )


def _any_in_flight(room: Dict[str, Any], submissions: Dict[str, Any]) -> bool:
    return any(is_in_flight(submissions.get(cid)) for cid in room["players"])


def _close_scoring(
    room: Dict[str, Any], submissions: Dict[str, Any], now: float
) -> None:
    """Fin de la phase de notation : résultats en mode IA, vote en gratuit
    (sauté si un seul joueur : rien à voter)."""
    if room["settings"].get("mode") == "free" and len(room["players"]) > 1:
        room["state"] = "voting"
        room["round"]["voting_until"] = now + VOTING_SECONDS
    else:
        finish_round(room, submissions)


def advance_clock(
    room: Dict[str, Any],
    submissions: Dict[str, Any],
    now: float,
    votes: Optional[Dict[str, str]] = None,
) -> bool:
    """Applique les transitions dues au temps. Rend True si l'état a changé."""
    rnd = room.get("round")
    if not rnd:
        return False
    # Une manche qui ENTRE en `voting` dans cet appel doit recevoir sa fenêtre
    # complète : sans cette garde, un `votes` déjà rempli (valeurs périmées ou
    # étrangères à cette manche, ex. manche précédente) ferait s'effondrer
    # scoring → voting → results en un seul appel, et la phase de vote ne
    # serait jamais vue par personne.
    entered_state = room["state"]
    changed = False
    if room["state"] == "drawing" and now >= rnd["ends_at"]:
        room["state"] = "scoring"
        rnd["scoring_since"] = now
        changed = True
    if room["state"] == "scoring":
        since = rnd.get("scoring_since") or rnd["ends_at"]
        if (
            _all_terminal(room, submissions)
            or (
                now >= since + SCORING_SECONDS and not _any_in_flight(room, submissions)
            )
            or now >= since + SCORING_HARD_CAP_SECONDS
        ):
            _close_scoring(room, submissions, now)
            changed = True
    if entered_state == "voting" and room["state"] == "voting":
        votes = votes or {}
        until = rnd.get("voting_until") or now
        if _everyone_voted(room, votes) or now >= until:
            finish_round(room, submissions, votes)
            changed = True
    return changed


def next_wake(room: Dict[str, Any], now: float) -> Optional[float]:
    """Prochain instant où le chrono peut faire bouger l'état, strictement
    dans le futur (jamais un réveil dans le passé, qui bouclerait à vide)."""
    rnd = room.get("round")
    if not rnd:
        return None
    if room["state"] == "drawing":
        return float(rnd["ends_at"])
    if room["state"] == "scoring":
        since = rnd.get("scoring_since") or rnd["ends_at"]
        for when in (since + SCORING_SECONDS, since + SCORING_HARD_CAP_SECONDS):
            if when > now:
                return float(when)
    if room["state"] == "voting":
        until = rnd.get("voting_until")
        return float(until) if until and until > now else None
    return None


def finish_round(
    room: Dict[str, Any],
    submissions: Dict[str, Any],
    votes: Optional[Dict[str, str]] = None,
) -> None:
    rnd = room["round"]
    ranking = []
    if room["settings"].get("mode") == "free":
        # Mode libre : pas de note IA, chaque joueur présent est classé par
        # nombre de votes reçus — le statut de soumission est conservé tel
        # quel (il ne représente plus une note).
        counts: Dict[str, int] = {}
        for voted in (votes or {}).values():
            counts[voted] = counts.get(voted, 0) + 1
        for cid, player in room["players"].items():
            sub = submissions.get(cid) or {}
            status = sub.get("status", "pending")
            score = counts.get(cid, 0)
            player["total_score"] = player.get("total_score", 0) + score
            ranking.append(
                {"cid": cid, "name": player["name"], "score": score, "status": status}
            )
        # Tri stable : à égalité de votes, l'ordre d'insertion (celui des
        # joueurs du salon) est préservé.
        ranking.sort(key=lambda r: -r["score"])
    else:
        for cid, player in room["players"].items():
            sub = submissions.get(cid) or {}
            status = sub.get("status", "pending")
            score_opt: Optional[int] = sub.get("score") if status == "scored" else None
            if score_opt is not None:
                player["total_score"] = player.get("total_score", 0) + score_opt
            ranking.append(
                {
                    "cid": cid,
                    "name": player["name"],
                    "score": score_opt,
                    "status": status,
                }
            )
        ranking.sort(key=lambda r: (r["score"] is None, -(r["score"] or 0)))
    # L'historique garde un sujet LÉGER : en hardcore, `image` est une data-URL
    # JPEG (dizaines de Ko) qui, empilée sur 5 manches et rediffusée à chaque
    # état, gonflerait le document salon — on garde l'URL d'origine, jamais la
    # data-URL. Le front n'y lit que `ranking` et `subject.title`.
    subject = rnd["subject"]
    light_subject = {k: v for k, v in subject.items() if k != "image"} | {
        "image": subject.get("original_image") or subject["image"]
    }
    room["history"].append({"subject": light_subject, "ranking": ranking})
    room["state"] = "final" if rnd["index"] >= room["settings"]["rounds"] else "results"


def public_state(
    room: Dict[str, Any],
    submissions: Dict[str, Any],
    now: float,
    votes: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    # Les vignettes sortent dès le vote (il faut les voir pour voter) ; le
    # sujet original (image de référence non filtrée) reste caché jusqu'aux
    # résultats, pour ne pas trahir la réponse pendant qu'on vote encore.
    reveal_thumbs = room["state"] in ("voting", "results", "final")
    reveal_original = room["state"] in ("results", "final")
    rnd = room.get("round")
    public_round = None
    if rnd:
        subs = {}
        for cid in room["players"]:
            sub = submissions.get(cid) or {}
            entry = {
                "status": sub.get("status", "pending"),
                "score": sub.get("score"),
                "recognized_rank": sub.get("recognized_rank"),
            }
            if reveal_thumbs:
                entry["thumbnail"] = sub.get("thumbnail")
            subs[cid] = entry
        subject = dict(rnd["subject"])
        if not reveal_original:
            subject.pop("original_image", None)
        public_round = {**rnd, "subject": subject, "submissions": subs}
        if room["state"] in ("voting", "results", "final"):
            counts: Dict[str, int] = {}
            for voted in (votes or {}).values():
                counts[voted] = counts.get(voted, 0) + 1
            public_round["votes"] = counts
    return {
        "state": room["state"],
        "settings": room["settings"],
        "round": public_round,
        "history": room["history"],
        "messages": room.get("messages", []),
        "players": [
            {
                "id": cid,
                "name": p["name"],
                "total_score": p.get("total_score", 0),
                "is_host": cid == room["host"],
                "is_guest": p.get("user_id") is None,
            }
            for cid, p in room["players"].items()
        ],
        "server_now": now,
    }
