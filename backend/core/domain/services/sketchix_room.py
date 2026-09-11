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
THUMBNAIL_MAX_BYTES = 10_000
TERMINAL = frozenset({"scored", "guest", "failed"})
DEFAULT_SETTINGS: Dict[str, Any] = {
    "difficulty": "Normal",
    "round_seconds": 60,
    "rounds": 3,
}


def room_key(code: str) -> str:
    return f"sketchix_room_{code.upper()}"


def group_name(code: str) -> str:
    return f"sketchix_{code.upper()}"


def status_key(code: str, index: int, cid: str) -> str:
    return f"sketchix_status_{code.upper()}_{index}_{cid}"


def thumb_key(code: str, index: int, cid: str) -> str:
    return f"sketchix_thumb_{code.upper()}_{index}_{cid}"


def fresh_room() -> Dict[str, Any]:
    return {
        "host": None,
        "players": {},
        "state": "lobby",
        "settings": dict(DEFAULT_SETTINGS),
        "round": None,
        "history": [],
        "messages": [],
    }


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
    return out


def new_round(
    index: int, character: Dict[str, Any], now: float, round_seconds: int
) -> Dict[str, Any]:
    return {
        "index": index,
        "character": character,
        "started_at": now,
        "ends_at": now + round_seconds,
        "scoring_since": None,
    }


def accepts_submission(room: Dict[str, Any], now: float) -> bool:
    rnd = room.get("round")
    if not rnd:
        return False
    if room["state"] == "scoring":
        return True
    return room["state"] == "drawing" and now >= rnd["ends_at"] - GRACE_SECONDS


def _all_terminal(room: Dict[str, Any], submissions: Dict[str, Any]) -> bool:
    return all(
        submissions.get(cid, {}).get("status") in TERMINAL for cid in room["players"]
    )


def advance_clock(
    room: Dict[str, Any], submissions: Dict[str, Any], now: float
) -> bool:
    """Applique les transitions dues au temps. Rend True si l'état a changé."""
    rnd = room.get("round")
    if not rnd:
        return False
    changed = False
    if room["state"] == "drawing" and now >= rnd["ends_at"]:
        room["state"] = "scoring"
        rnd["scoring_since"] = now
        changed = True
    if room["state"] == "scoring":
        since = rnd.get("scoring_since") or rnd["ends_at"]
        if _all_terminal(room, submissions) or now >= since + SCORING_SECONDS:
            finish_round(room, submissions)
            changed = True
    return changed


def finish_round(room: Dict[str, Any], submissions: Dict[str, Any]) -> None:
    rnd = room["round"]
    ranking = []
    for cid, player in room["players"].items():
        sub = submissions.get(cid) or {}
        status = sub.get("status", "pending")
        score: Optional[int] = sub.get("score") if status == "scored" else None
        if score is not None:
            player["total_score"] = player.get("total_score", 0) + score
        ranking.append(
            {"cid": cid, "name": player["name"], "score": score, "status": status}
        )
    ranking.sort(key=lambda r: (r["score"] is None, -(r["score"] or 0)))
    room["history"].append({"character": rnd["character"], "ranking": ranking})
    room["state"] = "final" if rnd["index"] >= room["settings"]["rounds"] else "results"


def public_state(
    room: Dict[str, Any], submissions: Dict[str, Any], now: float
) -> Dict[str, Any]:
    reveal = room["state"] in ("results", "final")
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
            if reveal:
                entry["thumbnail"] = sub.get("thumbnail")
            subs[cid] = entry
        public_round = {**rnd, "submissions": subs}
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
