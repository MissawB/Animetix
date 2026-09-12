# Sketchix v2 (modes, styles, hardcore) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Une page d'avant-partie pour Sketchix qui choisit le mode (IA en Bx / gratuit au vote), le style du sujet (personnage / case de manga / affiche) et un interrupteur hardcore (image filtrée, original révélé), branchée sur le salon v1.

**Architecture:** On étend le salon existant : `settings` gagne `mode`/`style`/`hardcore`, `round.character` devient `round.subject`, le consumer tire le sujet selon le style (catalogue Character / catalogue Anime / table `SketchixSubject` alimentée par une ingestion MangaZero) et applique les filtres hardcore au lancement ; un état `voting` et une action `vote` (clé cache par votant) portent le mode gratuit ; le service de notation choisit sa cible (CCIP ou CLIP anime) et ses bornes par style, et refuse (409, zéro Bx) un style non calibré. Le frontend remplace la page d'entrée par la page d'avant-partie et ajoute `SketchixVote`.

**Tech Stack:** Django + Channels + DRF + django-storages (bucket privé), PIL, dependency-injector, CCIP ONNX + OpenCLIP anime, React 18 + TypeScript + Tailwind tokens, vitest + RTL, pytest.

**Spec:** `docs/specs/2026-09-12-sketchix-modes-design.md` (v2) ; v1 : `docs/specs/2026-09-11-sketchix-design.md`.

## Global Constraints

- Worktree `.claude/worktrees/sketchix`, branche `worktree-sketchix` (déjà fusionnée avec `main` a66f6681). Commits `git -c core.autocrlf=false commit`, message terminé par une ligne vide puis `Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>`. Ne jamais stager `.superpowers/`.
- Backend (PowerShell, racine du worktree) : `& "C:\Users\bahma\PycharmProjects\Projet solo\Double_scenario_Project\.venv\Scripts\python.exe" -m pytest <fichiers> -q -p no:cacheprovider`. Lint : depuis `backend/` `& "<venv>\python.exe" ..\scripts\run_in_venv.py --venv "C:\Users\bahma\PycharmProjects\Projet solo\Double_scenario_Project\.venv-tools" -m mypy .` ; depuis la racine `-m ruff check backend tests scripts` et `-m black backend tests scripts`.
- Frontend depuis `frontend/` (node_modules = jonction, jamais `npm install`) : `npx vitest run <fichiers> --project unit`, `npm run check-types`, `npm run lint`. Échecs pré-existants de `main` à ignorer : `nightInks.guard` (cartes Profil), `translationCompleteness` (`reader.*`), et côté backend `test_frontend_service_urls_resolve` (`/api/v1/profiles/usage/`).
- Fichiers UTF-8, commentaires en français, outils Write/Edit uniquement. Aucune couleur en dur côté frontend (tokens `surface-*`, `accent-ink`, `info-ink`, `warning-ink`, `on-accent`, `shu`, `kon`). Chaînes via `t('games.sketchix.…', 'défaut')`.
- Règles de notation : inférence avant débit ; **style non calibré → 409 avant toute inférence, zéro Bx** ; le document salon n'a qu'un écrivain (le consumer) ; une clé cache = un écrivain.
- Nouveaux réglages : `mode ∈ {"ai","free"}` (défaut `ai`), `style ∈ {"character","manga","poster"}` (défaut `character`), `hardcore: bool` (défaut `false`). `VOTING_SECONDS = 30`. Hardcore : sortie JPEG q70, côté max 512, ≤ 120 000 octets ; jamais `edges`+`pixelate` ; toujours un filtre parmi `blur/posterize/invert/hue_shift`.
- Le prix reste `sketchix_score` (6 Bx) pour les trois styles.
- `schema.yaml` se régénère sur SQLite (règle projet) : `& "<venv>\python.exe" backend\manage.py spectacular --file schema.yaml` sans `DATABASE_URL` Postgres dans l'environnement ; vérifier par `git diff --stat schema.yaml` que seul `SketchixSubject`/les nouveaux endpoints bougent.

---

## File Map

Backend (créés) : `backend/core/domain/services/sketchix_filters.py` ; `backend/api/animetix/models/sketchix.py` ; `backend/api/animetix/migrations/0069_sketchixsubject.py` ; `backend/api/animetix/management/commands/build_sketchix_subjects.py` ; tests `tests/core/test_sketchix_filters.py`, `tests/api/test_sketchix_subject_model.py`, `tests/api/test_build_sketchix_subjects.py`, `tests/api/test_sketchix_config_view.py`.

Backend (modifiés) : `sketchix_room.py` (réglages, `subject`, `voting`, votes, `next_wake`), `sketchix_scoring.py` (cibles, bornes par style), `consumers/sketchix.py` (sujets par style, hardcore, `vote`, réveils `voting`), `api/games/sketchix.py` (style, 409 non calibré, `SketchixConfigView`), `urls/domains/games_urls.py`, `models/__init__.py`, `scripts/sketchix_calibrate.py` (`--style`), `docs/specs/2026-09-12-sketchix-modes-design.md` (§9).

Frontend (créés) : `components/sketchix/SketchixVote.tsx`, `SketchixEntry` réécrit (avant-partie), tests correspondants.

Frontend (modifiés) : `sketchixTypes.ts`, `sketchixService.ts` (`config()`), `useSketchixRound.ts` (`mode`), `SketchixRoom.tsx` (settings à la connexion, `voting`, caption, original), `SketchixLobbySetup.tsx` (3 réglages), `SketchixReference.tsx` (caption), `SketchixResults.tsx` (votes, original + filtres), `SketchixTimer` réutilisé pour `voting`.

---

### Task 1: Règles pures v2 — réglages, `subject`, `voting`, votes

**Files:**
- Modify: `backend/core/domain/services/sketchix_room.py`
- Modify: `tests/core/test_sketchix_room.py`
- Modify (renommage `character`→`subject`) : `backend/api/animetix/consumers/sketchix.py`, `backend/api/animetix/api/games/sketchix.py`, `tests/api/test_sketchix_consumer.py`, `tests/api/test_sketchix_score_view.py` — uniquement les accès `round["character"]` / `h["character"]` → `round["subject"]` / `h["subject"]`, sans autre changement (les tâches 5–6 refont le reste).

**Interfaces:**
- Produces:

```python
MODES = ("ai", "free"); STYLES = ("character", "manga", "poster"); VOTING_SECONDS = 30
DEFAULT_SETTINGS = {..., "mode": "ai", "style": "character", "hardcore": False}
def vote_key(code, index, voter_cid) -> str      # "sketchix_vote_<CODE>_<index>_<voter>"
def new_round(index, subject, now, round_seconds) -> dict   # {"index","subject","started_at","ends_at","scoring_since":None,"voting_until":None}
def accepts_vote(room, now) -> bool             # state == "voting" et now <= voting_until
def advance_clock(room, submissions, now, votes=None) -> bool
    # mode free : scoring → voting (voting_until = now + 30) quand tous terminaux / 20 s ; voting → finish quand tous ont voté ou voting_until ; un seul joueur : voting sauté
def finish_round(room, submissions, votes=None)  # mode free : score = votes reçus ; history entry {"subject", "ranking"}
def next_wake(room, now)                         # ajoute l'échéance voting_until
def public_state(room, submissions, now, votes=None)
    # révèle thumbnail dès "voting" ; masque subject.original_image hors results/final ; expose "votes": {cid: n} en voting/results/final ; "my_vote" est posé par le consumer
```

`votes` = `{voter_cid: voted_cid}` agrégé par le consumer.

- [ ] **Step 1: Tests qui échouent (ajouter à `tests/core/test_sketchix_room.py`)**

```python
def _subject():
    return {"kind": "character", "title": "T", "image": "i", "external_id": "1"}


def test_settings_defaults_include_mode_style_hardcore():
    s = sr.fresh_room()["settings"]
    assert s["mode"] == "ai" and s["style"] == "character" and s["hardcore"] is False


def test_normalize_settings_mode_style_hardcore():
    cur = dict(sr.DEFAULT_SETTINGS)
    out = sr.normalize_settings({"mode": "free", "style": "poster", "hardcore": True}, cur)
    assert out["mode"] == "free" and out["style"] == "poster" and out["hardcore"] is True
    out = sr.normalize_settings({"mode": "cheat", "style": "photo", "hardcore": "yes"}, cur)
    assert out["mode"] == "ai" and out["style"] == "character" and out["hardcore"] is False
    out = sr.normalize_settings({"rounds": 2}, {**cur, "mode": "free", "style": "manga", "hardcore": True})
    assert out["mode"] == "free" and out["style"] == "manga" and out["hardcore"] is True


def test_vote_key_format():
    assert sr.vote_key("abc", 2, "cid-v") == "sketchix_vote_ABC_2_cid-v"


def test_new_round_carries_subject_and_voting_until():
    rnd = sr.new_round(1, _subject(), 10.0, 30)
    assert rnd["subject"] == _subject() and rnd["voting_until"] is None


def _free_room(state="scoring", players=("h", "g", "x")):
    room = sr.fresh_room()
    room["host"] = "h"
    room["settings"]["mode"] = "free"
    room["state"] = state
    room["players"] = {
        c: {"name": c.upper(), "channel": f"c-{c}", "user_id": None, "total_score": 0}
        for c in players
    }
    room["round"] = sr.new_round(1, _subject(), 40.0, 60)
    room["round"]["scoring_since"] = 100.0
    return room


def test_free_mode_goes_to_voting_when_all_submitted():
    room = _free_room()
    subs = {c: {"status": "guest"} for c in room["players"]}
    assert sr.advance_clock(room, subs, now=101.0)
    assert room["state"] == "voting"
    assert room["round"]["voting_until"] == 101.0 + sr.VOTING_SECONDS


def test_free_mode_skips_voting_when_alone():
    room = _free_room(players=("h",))
    assert sr.advance_clock(room, {"h": {"status": "guest"}}, now=101.0)
    assert room["state"] == "results"
    assert room["history"][0]["ranking"][0]["score"] == 0


def test_ai_mode_never_enters_voting():
    room = _free_room()
    room["settings"]["mode"] = "ai"
    subs = {c: {"status": "scored", "score": 10} for c in room["players"]}
    sr.advance_clock(room, subs, now=101.0)
    assert room["state"] == "results"


def test_accepts_vote_only_during_voting_window():
    room = _free_room(state="voting")
    room["round"]["voting_until"] = 130.0
    assert sr.accepts_vote(room, now=120.0)
    assert not sr.accepts_vote(room, now=131.0)
    room["state"] = "scoring"
    assert not sr.accepts_vote(room, now=120.0)


def test_voting_finishes_when_everyone_voted_and_scores_votes():
    room = _free_room(state="voting")
    room["round"]["voting_until"] = 130.0
    subs = {c: {"status": "guest"} for c in room["players"]}
    votes = {"h": "g", "g": "x", "x": "g"}
    assert sr.advance_clock(room, subs, now=110.0, votes=votes)
    assert room["state"] == "results"
    ranking = room["history"][0]["ranking"]
    assert [(r["cid"], r["score"]) for r in ranking] == [("g", 2), ("x", 1), ("h", 0)]
    assert room["players"]["g"]["total_score"] == 2


def test_voting_times_out():
    room = _free_room(state="voting")
    room["round"]["voting_until"] = 130.0
    subs = {c: {"status": "guest"} for c in room["players"]}
    assert not sr.advance_clock(room, subs, now=129.0, votes={"h": "g"})
    assert sr.advance_clock(room, subs, now=130.0, votes={"h": "g"})
    assert room["state"] == "results"


def test_next_wake_in_voting_is_voting_until():
    room = _free_room(state="voting")
    room["round"]["voting_until"] = 130.0
    assert sr.next_wake(room, now=110.0) == 130.0


def test_public_state_reveals_thumbnails_in_voting_and_hides_original():
    room = _free_room(state="voting")
    room["round"]["voting_until"] = 130.0
    room["round"]["subject"] = {**_subject(), "image": "data:filtered", "original_image": "https://orig", "filters": ["blur"]}
    subs = {"h": {"status": "guest", "thumbnail": "data:image/jpeg;base64,A"}}
    pub = sr.public_state(room, subs, now=110.0, votes={"g": "h"})
    assert pub["round"]["submissions"]["h"]["thumbnail"] == "data:image/jpeg;base64,A"
    assert "original_image" not in pub["round"]["subject"]
    assert pub["round"]["subject"]["filters"] == ["blur"]
    assert pub["round"]["votes"] == {"h": 1}
    room["state"] = "results"
    pub = sr.public_state(room, subs, now=110.0, votes={"g": "h"})
    assert pub["round"]["subject"]["original_image"] == "https://orig"
```

Adapter les tests v1 qui construisent `new_round(1, {"title": …}, …)` : le dict devient `_subject()`-like (avec `kind`), et `history[0]["character"]` → `history[0]["subject"]`.

- [ ] **Step 2: Vérifier l'échec** — `pytest tests/core/test_sketchix_room.py` : AttributeError/KeyError sur `vote_key`, `voting_until`, `subject`.

- [ ] **Step 3: Implémenter**

Dans `sketchix_room.py` :

```python
MODES = ("ai", "free")
STYLES = ("character", "manga", "poster")
VOTING_SECONDS = 30
DEFAULT_SETTINGS: Dict[str, Any] = {
    "difficulty": "Normal",
    "round_seconds": 60,
    "rounds": 3,
    "mode": "ai",
    "style": "character",
    "hardcore": False,
}


def vote_key(code: str, index: int, voter_cid: str) -> str:
    return f"sketchix_vote_{code.upper()}_{index}_{voter_cid}"
```

Dans `normalize_settings`, après le bloc `rounds` :

```python
    if "mode" in raw:
        out["mode"] = raw["mode"] if raw["mode"] in MODES else DEFAULT_SETTINGS["mode"]
    if "style" in raw:
        out["style"] = raw["style"] if raw["style"] in STYLES else DEFAULT_SETTINGS["style"]
    if "hardcore" in raw:
        out["hardcore"] = raw["hardcore"] is True
```

`new_round(index, subject, now, round_seconds)` : clé `"subject"` au lieu de `"character"`, plus `"voting_until": None`.

```python
def accepts_vote(room: Dict[str, Any], now: float) -> bool:
    rnd = room.get("round")
    return bool(
        rnd and room["state"] == "voting" and rnd.get("voting_until") is not None
        and now <= rnd["voting_until"]
    )


def _everyone_voted(room: Dict[str, Any], votes: Dict[str, str]) -> bool:
    return all(cid in votes for cid in room["players"])
```

`advance_clock(room, submissions, now, votes=None)` : après le bloc `scoring` (qui appelait `finish_round`), remplacer l'appel par `_close_scoring(room, submissions, now)` :

```python
def _close_scoring(room, submissions, now) -> None:
    """Fin de la phase de notation : résultats en mode IA, vote en gratuit
    (sauté si un seul joueur : rien à voter)."""
    if room["settings"].get("mode") == "free" and len(room["players"]) > 1:
        room["state"] = "voting"
        room["round"]["voting_until"] = now + VOTING_SECONDS
    else:
        finish_round(room, submissions)
```

puis ajouter dans `advance_clock` :

```python
    if room["state"] == "voting":
        votes = votes or {}
        until = rnd.get("voting_until") or now
        if _everyone_voted(room, votes) or now >= until:
            finish_round(room, submissions, votes)
            changed = True
```

`finish_round(room, submissions, votes=None)` : en mode `free`, `score` = `sum(1 for v in (votes or {}).values() if v == cid)` pour chaque joueur présent (statut conservé), tri décroissant ; cumul ; `history.append({"subject": rnd["subject"], "ranking": ranking})`. En mode `ai`, inchangé (score des `scored`).

`next_wake` : ajouter `if room["state"] == "voting": until = rnd.get("voting_until"); return float(until) if until and until > now else None`.

`public_state(room, submissions, now, votes=None)` :

```python
    reveal_thumbs = room["state"] in ("voting", "results", "final")
    reveal_original = room["state"] in ("results", "final")
    ...
        subject = dict(rnd["subject"])
        if not reveal_original:
            subject.pop("original_image", None)
        public_round = {**rnd, "subject": subject, "submissions": subs}
        if room["state"] in ("voting", "results", "final"):
            counts: Dict[str, int] = {}
            for voted in (votes or {}).values():
                counts[voted] = counts.get(voted, 0) + 1
            public_round["votes"] = counts
```

Renommer les accès `character` → `subject` dans le consumer, la vue et leurs tests (Step 1).

- [ ] **Step 4: Vérifier** — `pytest tests/core/test_sketchix_room.py tests/api/test_sketchix_consumer.py tests/api/test_sketchix_score_view.py` PASS.

- [ ] **Step 5: Commit** — `feat(sketchix): reglages v2, sujet generalise, phase de vote`.

---

### Task 2: Filtres hardcore (`sketchix_filters.py`)

**Files:**
- Create: `backend/core/domain/services/sketchix_filters.py`
- Test: `tests/core/test_sketchix_filters.py`

**Interfaces:**
- Produces:

```python
FILTERS = ("pixelate", "blur", "posterize", "invert", "edges", "swirl", "tiles", "hue_shift")
SILHOUETTE = frozenset({"blur", "posterize", "invert", "hue_shift"})
MAX_SIDE = 512; MAX_BYTES = 120_000
@dataclass(frozen=True)
class HardcoreResult: image_bytes: bytes; filters: List[str]; mime: str = "image/jpeg"
def choose_filters(seed: str) -> List[str]           # 2–3 noms, règles respectées, déterministe
def apply_filter(img: Image.Image, name: str, rng: random.Random) -> Image.Image
def apply_hardcore(image_bytes: bytes, seed: str) -> HardcoreResult
def to_data_url(result: HardcoreResult) -> str        # "data:image/jpeg;base64,..."
```

- [ ] **Step 1: Tests qui échouent**

```python
# tests/core/test_sketchix_filters.py
"""Les filtres hardcore : reproductibles, lisibles (règles de composition),
bornés en taille. PIL seul, aucune I/O."""

import io
import random

import pytest
from core.domain.services import sketchix_filters as sf
from PIL import Image


def _photo(w=640, h=480) -> bytes:
    img = Image.new("RGB", (w, h))
    px = img.load()
    for x in range(w):
        for y in range(h):
            px[x, y] = (x * 255 // w, y * 255 // h, (x + y) % 256)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def test_choose_filters_is_deterministic_and_respects_rules():
    for seed in ("ABC:1", "ABC:2", "XYZ:5", "QQQ:3", "AAA:9", "BBB:7"):
        chosen = sf.choose_filters(seed)
        assert chosen == sf.choose_filters(seed)
        assert 2 <= len(chosen) <= 3 and len(set(chosen)) == len(chosen)
        assert set(chosen) <= set(sf.FILTERS)
        assert not ({"edges", "pixelate"} <= set(chosen))
        assert set(chosen) & sf.SILHOUETTE


@pytest.mark.parametrize("name", sf.FILTERS)
def test_each_filter_keeps_size_and_mode(name):
    img = Image.open(io.BytesIO(_photo(300, 200))).convert("RGB")
    out = sf.apply_filter(img, name, random.Random(1))
    assert out.size == (300, 200) and out.mode == "RGB"


def test_apply_hardcore_bounds_output_and_lists_filters():
    res = sf.apply_hardcore(_photo(1600, 1200), seed="ABC:1")
    assert res.mime == "image/jpeg"
    assert len(res.image_bytes) <= sf.MAX_BYTES
    out = Image.open(io.BytesIO(res.image_bytes))
    assert max(out.size) <= sf.MAX_SIDE
    assert res.filters == sf.choose_filters("ABC:1")


def test_apply_hardcore_changes_pixels():
    src = _photo(400, 300)
    res = sf.apply_hardcore(src, seed="ABC:1")
    a = Image.open(io.BytesIO(src)).convert("RGB").resize((64, 48))
    b = Image.open(io.BytesIO(res.image_bytes)).convert("RGB").resize((64, 48))
    diff = sum(abs(p - q) for pa, pb in zip(a.getdata(), b.getdata(), strict=True) for p, q in zip(pa, pb, strict=True))
    assert diff > 64 * 48 * 3 * 10


def test_to_data_url_prefix():
    res = sf.apply_hardcore(_photo(), seed="ABC:1")
    assert sf.to_data_url(res).startswith("data:image/jpeg;base64,")


def test_apply_hardcore_rejects_garbage():
    with pytest.raises(ValueError):
        sf.apply_hardcore(b"not an image", seed="ABC:1")
```

- [ ] **Step 2: Vérifier l'échec** — ModuleNotFoundError.

- [ ] **Step 3: Implémenter**

```python
# backend/core/domain/services/sketchix_filters.py
"""Sketchix hardcore — déformer l'image sans la rendre indevinable.

Deux à trois filtres tirés au sort par une graine (code du salon + index de
manche) : tous les joueurs voient la même image, et la manche se rejoue à
l'identique. Règles : jamais `edges` + `pixelate` ensemble (illisible) ; au
moins un filtre qui préserve la silhouette. PIL seul, aucune I/O.
"""

import base64
import io
import math
import random
from dataclasses import dataclass
from typing import List

from PIL import Image, ImageFilter, ImageOps

FILTERS = ("pixelate", "blur", "posterize", "invert", "edges", "swirl", "tiles", "hue_shift")
SILHOUETTE = frozenset({"blur", "posterize", "invert", "hue_shift"})
MAX_SIDE = 512
MAX_BYTES = 120_000


@dataclass(frozen=True)
class HardcoreResult:
    image_bytes: bytes
    filters: List[str]
    mime: str = "image/jpeg"


def choose_filters(seed: str) -> List[str]:
    rng = random.Random(seed)
    while True:
        k = rng.choice((2, 3))
        chosen = rng.sample(FILTERS, k)
        if {"edges", "pixelate"} <= set(chosen):
            continue
        if not set(chosen) & SILHOUETTE:
            continue
        return chosen


def _pixelate(img, rng):
    block = rng.randint(12, 28)
    small = img.resize((max(1, img.width // block), max(1, img.height // block)), Image.NEAREST)
    return small.resize(img.size, Image.NEAREST)


def _blur(img, rng):
    return img.filter(ImageFilter.GaussianBlur(rng.randint(4, 9)))


def _posterize(img, rng):
    return ImageOps.posterize(img, rng.randint(2, 3))


def _invert(img, rng):
    return ImageOps.invert(img)


def _edges(img, rng):
    threshold = rng.randint(40, 90)
    edges = img.convert("L").filter(ImageFilter.FIND_EDGES)
    return edges.point(lambda v: 0 if v > threshold else 255).convert("RGB")


def _swirl(img, rng):
    angle = math.radians(rng.randint(60, 140))
    w, h = img.size
    cx, cy, radius = w / 2, h / 2, min(w, h) / 2
    src = img.load()
    out = Image.new("RGB", img.size)
    dst = out.load()
    for y in range(h):
        for x in range(w):
            dx, dy = x - cx, y - cy
            r = math.hypot(dx, dy)
            if r < radius:
                a = math.atan2(dy, dx) + angle * (1 - r / radius)
                sx, sy = int(cx + r * math.cos(a)), int(cy + r * math.sin(a))
                dst[x, y] = src[min(max(sx, 0), w - 1), min(max(sy, 0), h - 1)]
            else:
                dst[x, y] = src[x, y]
    return out


def _tiles(img, rng):
    w, h = img.size
    tw, th = w // 3, h // 3
    boxes = [(c * tw, r * th, (c + 1) * tw, (r + 1) * th) for r in range(3) for c in range(3)]
    order = list(range(9))
    rng.shuffle(order)
    out = Image.new("RGB", img.size)
    for dst_i, src_i in enumerate(order):
        out.paste(img.crop(boxes[src_i]), boxes[dst_i][:2])
    return out


def _hue_shift(img, rng):
    shift = rng.randint(90, 270) * 255 // 360
    h, s, v = img.convert("HSV").split()
    h = h.point(lambda p: (p + shift) % 256)
    return Image.merge("HSV", (h, s, v)).convert("RGB")


_APPLY = {
    "pixelate": _pixelate, "blur": _blur, "posterize": _posterize, "invert": _invert,
    "edges": _edges, "swirl": _swirl, "tiles": _tiles, "hue_shift": _hue_shift,
}


def apply_filter(img: Image.Image, name: str, rng: random.Random) -> Image.Image:
    return _APPLY[name](img.convert("RGB"), rng)


def _encode(img: Image.Image, quality: int) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality, optimize=True)
    return buf.getvalue()


def apply_hardcore(image_bytes: bytes, seed: str) -> HardcoreResult:
    try:
        img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    except Exception as e:
        raise ValueError("Image d'origine illisible") from e
    img.thumbnail((MAX_SIDE, MAX_SIDE))  # ≤ 512 AVANT les filtres : swirl est en O(pixels)
    names = choose_filters(seed)
    rng = random.Random(seed + ":params")
    for name in names:
        img = apply_filter(img, name, rng)
    data = _encode(img, 70)
    if len(data) > MAX_BYTES:
        data = _encode(img, 60)
    if len(data) > MAX_BYTES:
        img.thumbnail((384, 384))
        data = _encode(img, 60)
    return HardcoreResult(image_bytes=data, filters=names)


def to_data_url(result: HardcoreResult) -> str:
    return f"data:{result.mime};base64," + base64.b64encode(result.image_bytes).decode()
```

- [ ] **Step 4: Vérifier** — `pytest tests/core/test_sketchix_filters.py` PASS (le swirl en Python pur sur 512² ≈ 0,3 s : acceptable, une fois par manche).

- [ ] **Step 5: Commit** — `feat(sketchix): filtres hardcore reproductibles`.

---

### Task 3: Modèle `SketchixSubject`, migration, `schema.yaml`

**Files:**
- Create: `backend/api/animetix/models/sketchix.py`, `backend/api/animetix/migrations/0069_sketchixsubject.py` (générée par `makemigrations`)
- Modify: `backend/api/animetix/models/__init__.py` (import + `__all__`), `schema.yaml` (régénéré)
- Test: `tests/api/test_sketchix_subject_model.py`

**Interfaces:**
- Produces:

```python
class SketchixSubject(models.Model):
    kind = CharField(max_length=16, db_index=True)          # "manga"
    title = CharField(max_length=255)
    series_slug = CharField(max_length=128)
    external_id = CharField(max_length=64)
    image = ImageField(upload_to="sketchix/manga/")
    caption = TextField(blank=True, default="")
    rank = IntegerField(db_index=True)
    source_ref = CharField(max_length=255, unique=True)
    created_at = DateTimeField(auto_now_add=True)
    @classmethod
    def pool(cls, kind: str, limit: int, exclude_titles: Iterable[str]) -> "QuerySet[SketchixSubject]"  # ordre rank, [:limit], titres exclus
```

- [ ] **Step 1: Test qui échoue**

```python
# tests/api/test_sketchix_subject_model.py
import pytest
from animetix.models import SketchixSubject
from django.core.files.base import ContentFile


def _mk(i, title=None):
    return SketchixSubject.objects.create(
        kind="manga", title=title or f"Manga {i}", series_slug=f"manga-{i}", external_id=str(i),
        image=ContentFile(b"jpeg", name=f"p{i}.jpg"), caption="c", rank=i, source_ref=f"manga-{i}/000.jpg#f0",
    )


@pytest.mark.django_db
def test_pool_orders_by_rank_limits_and_excludes_titles():
    for i in (5, 1, 3, 2, 4):
        _mk(i)
    got = [s.rank for s in SketchixSubject.pool("manga", limit=3, exclude_titles={"Manga 2"})]
    assert got == [1, 3, 4]


@pytest.mark.django_db
def test_source_ref_is_unique():
    _mk(1)
    with pytest.raises(Exception):
        _mk(2).__class__.objects.create(kind="manga", title="x", series_slug="x", external_id="9",
                                        image=ContentFile(b"j", name="x.jpg"), rank=9, source_ref="manga-1/000.jpg#f0")
```

- [ ] **Step 2: Vérifier l'échec** — ImportError.

- [ ] **Step 3: Implémenter** — le modèle ci-dessus dans `models/sketchix.py` (docstring : « sujets de Sketchix hors catalogue ; en v2 seulement des cases de manga MangaZero, images sur le storage par défaut — bucket privé en prod, URL signée via `image.url` ») ; `pool` :

```python
    @classmethod
    def pool(cls, kind, limit, exclude_titles):
        return cls.objects.filter(kind=kind).exclude(title__in=list(exclude_titles)).order_by("rank")[:limit]
```

Export dans `models/__init__.py`. Puis `& "<venv>\python.exe" backend\manage.py makemigrations animetix -n sketchixsubject` (vérifier le numéro 0069 ; si un autre 0069 existe après la fusion de `main`, laisser Django choisir et adapter le nom dans le commit). Régénérer `schema.yaml` sur SQLite (Global Constraints) ; contrôler le diff.

- [ ] **Step 4: Vérifier** — `pytest tests/api/test_sketchix_subject_model.py` PASS ; `manage.py makemigrations --check` propre.

- [ ] **Step 5: Commit** — `feat(sketchix): modele SketchixSubject pour les cases de manga`.

---

### Task 4: Ingestion MangaZero — `build_sketchix_subjects`

**Files:**
- Create: `backend/api/animetix/management/commands/build_sketchix_subjects.py`
- Test: `tests/api/test_build_sketchix_subjects.py`

**Interfaces:**
- Consumes: `SketchixSubject` (Task 3) ; `get_container().core.catalog_service().load_data("Manga")["db"]` (items `{"id","title","image",...}` triés par popularité) ; `default_storage`.
- Produces: commande `build_sketchix_subjects --annotations <path> --pages-dir <dir> [--limit 800] [--series slug …] [--dry-run]` et fonctions pures testables :

```python
def normalise(s: str) -> str                                   # minuscules, ascii, alnum+espace
def match_series(slug: str, catalog_titles: Dict[str, dict]) -> Optional[dict]   # difflib ≥ 0.85
def dominant_frame(page: dict, page_w: int, page_h: int) -> Optional[dict]        # règles §4.2
def crop_frame(img: Image.Image, bbox) -> Image.Image                              # recadre + thumbnail 768
```

- [ ] **Step 1: Tests qui échouent**

```python
# tests/api/test_build_sketchix_subjects.py
"""L'ingestion MangaZero : la case dominante, la correspondance de série,
l'idempotence — sur une fixture, storage local, sans réseau."""

import io
import json
from unittest.mock import MagicMock

import pytest
from animetix.management.commands import build_sketchix_subjects as cmd
from animetix.models import SketchixSubject
from django.core.management import call_command
from PIL import Image


def _page(frames):
    return {"image_path": "one-piece/000.jpg", "frames": frames}


def _frame(bbox, chars=1, dialogs=0, caption="cap"):
    return {"bbox": list(bbox), "characters": [{"id": "1", "bbox": list(bbox), "type": 0}] * chars,
            "dialogs": [{"bbox": [0, 0, 1, 1]}] * dialogs, "caption": caption}


def test_dominant_frame_picks_largest_eligible():
    page = _page([_frame((0, 0, 100, 100)), _frame((0, 0, 700, 800)), _frame((0, 0, 900, 900), chars=0)])
    assert cmd.dominant_frame(page, 1000, 1000)["bbox"] == [0, 0, 700, 800]


def test_dominant_frame_rejects_small_or_talky():
    assert cmd.dominant_frame(_page([_frame((0, 0, 500, 500))]), 1000, 1000) is None        # 25 % < 35 %
    assert cmd.dominant_frame(_page([_frame((0, 0, 700, 800), dialogs=3)]), 1000, 1000) is None


def test_match_series_uses_normalised_similarity():
    titles = {"One Piece": {"id": 13, "title": "One Piece"}, "Berserk": {"id": 2, "title": "Berserk"}}
    assert cmd.match_series("one-piece", titles)["id"] == 13
    assert cmd.match_series("20th-century-boys", titles) is None


def test_crop_frame_bounds_to_768():
    img = Image.new("RGB", (2000, 3000), "white")
    out = cmd.crop_frame(img, [100, 100, 1900, 2900])
    assert max(out.size) == 768


@pytest.fixture
def mangazero(tmp_path):
    pages = tmp_path / "pages" / "one-piece"
    pages.mkdir(parents=True)
    Image.new("RGB", (1000, 1000), "white").save(pages / "000.jpg")
    ann = tmp_path / "annotations.json"
    ann.write_text(json.dumps([_page([_frame((0, 0, 700, 800))]), {"image_path": "unknown/000.jpg", "frames": [_frame((0, 0, 700, 800))]}]))
    return ann, tmp_path / "pages"


@pytest.fixture
def catalog(mocker):
    cat = MagicMock()
    cat.load_data = MagicMock(return_value={"db": [{"id": 13, "title": "One Piece", "image": "x"}]})
    container = MagicMock()
    container.core.catalog_service.return_value = cat
    mocker.patch.object(cmd, "get_container", return_value=container)


@pytest.mark.django_db
def test_command_creates_subjects_idempotently(mangazero, catalog, settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path / "media")
    ann, pages = mangazero
    call_command("build_sketchix_subjects", annotations=str(ann), pages_dir=str(pages))
    call_command("build_sketchix_subjects", annotations=str(ann), pages_dir=str(pages))
    subs = list(SketchixSubject.objects.all())
    assert len(subs) == 1
    s = subs[0]
    assert s.title == "One Piece" and s.external_id == "13" and s.rank == 0
    assert s.source_ref == "one-piece/000.jpg#f0" and s.caption == "cap"
    assert s.image.name.startswith("sketchix/manga/one-piece/")


@pytest.mark.django_db
def test_dry_run_writes_nothing(mangazero, catalog, capsys):
    ann, pages = mangazero
    call_command("build_sketchix_subjects", annotations=str(ann), pages_dir=str(pages), dry_run=True)
    assert SketchixSubject.objects.count() == 0
    assert "one-piece/000.jpg#f0" in capsys.readouterr().out
```

- [ ] **Step 2: Vérifier l'échec** — ModuleNotFoundError.

- [ ] **Step 3: Implémenter**

```python
# backend/api/animetix/management/commands/build_sketchix_subjects.py
"""Alimente `SketchixSubject` (kind="manga") depuis MangaZero.

MangaZero (HF `jianzongwu/MangaZero`, paper DiffSensei) publie SEULEMENT les
annotations : `image_path` = `<série>/<page>.jpg`, `frames[]` (bbox,
characters[type], dialogs, caption). Les pages s'obtiennent en suivant les
instructions du dépôt DiffSensei (https://github.com/jianzongwu/DiffSensei)
et sont passées ici en `--pages-dir` (même arborescence).

Sélection : séries dont le slug correspond à un titre du catalogue Manga
(difflib ≥ 0,85, donc classées par popularité) ; par page, la case dominante
(≥ 35 % de la page, ≥ 1 personnage au visage net, ≤ 2 bulles). Recadrage,
768 px max, JPEG q85, storage par défaut sous `sketchix/manga/`. Idempotent
sur `source_ref`.
"""

import difflib
import io
import json
import os
import re
import unicodedata
from typing import Any, Dict, Iterable, Optional

from animetix.containers import get_container
from animetix.models import SketchixSubject
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from PIL import Image

MIN_AREA_RATIO = 0.35
MAX_DIALOGS = 2
MAX_SIDE = 768
MATCH_THRESHOLD = 0.85


def normalise(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def match_series(slug: str, catalog_titles: Dict[str, dict]) -> Optional[dict]:
    wanted = normalise(slug.replace("-", " "))
    best, best_ratio = None, 0.0
    for title, item in catalog_titles.items():
        ratio = difflib.SequenceMatcher(None, wanted, normalise(title)).ratio()
        if ratio > best_ratio:
            best, best_ratio = item, ratio
    return best if best_ratio >= MATCH_THRESHOLD else None


def dominant_frame(page: dict, page_w: int, page_h: int) -> Optional[dict]:
    best, best_area = None, 0
    for frame in page.get("frames", []):
        x0, y0, x1, y1 = frame["bbox"]
        area = max(0, x1 - x0) * max(0, y1 - y0)
        if area < MIN_AREA_RATIO * page_w * page_h:
            continue
        if not any(c.get("type") == 0 for c in frame.get("characters", [])):
            continue
        if len(frame.get("dialogs", [])) > MAX_DIALOGS:
            continue
        if area > best_area:
            best, best_area = frame, area
    return best


def crop_frame(img: Image.Image, bbox: Iterable[int]) -> Image.Image:
    x0, y0, x1, y1 = [int(v) for v in bbox]
    out = img.convert("RGB").crop((x0, y0, x1, y1))
    out.thumbnail((MAX_SIDE, MAX_SIDE))
    return out


class Command(BaseCommand):
    help = "Alimente les cases de manga de Sketchix depuis MangaZero."

    def add_arguments(self, parser):
        parser.add_argument("--annotations", required=True)
        parser.add_argument("--pages-dir", required=True)
        parser.add_argument("--limit", type=int, default=800)
        parser.add_argument("--series", nargs="*", default=None)
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **opts):
        with open(opts["annotations"], encoding="utf-8") as f:
            pages = json.load(f)
        catalog = get_container().core.catalog_service()
        items = (catalog.load_data("Manga") or {}).get("db", []) or []
        # rang = position dans le catalogue (trié par popularité)
        titles = {it["title"]: {**it, "rank": i} for i, it in enumerate(items) if it.get("title")}
        series_cache: Dict[str, Optional[dict]] = {}
        created = 0
        for page in pages:
            if created >= opts["limit"]:
                break
            slug, _, filename = page["image_path"].partition("/")
            if opts["series"] and slug not in opts["series"]:
                continue
            if slug not in series_cache:
                series_cache[slug] = match_series(slug, titles)
            match = series_cache[slug]
            if not match:
                continue
            path = os.path.join(opts["pages_dir"], slug, filename)
            if not os.path.exists(path):
                continue
            with Image.open(path) as img:
                frame = dominant_frame(page, img.width, img.height)
                if not frame:
                    continue
                idx = page["frames"].index(frame)
                source_ref = f"{page['image_path']}#f{idx}"
                if opts["dry_run"]:
                    self.stdout.write(f"{source_ref}  ->  {match['title']} (rank {match['rank']})")
                    created += 1
                    continue
                if SketchixSubject.objects.filter(source_ref=source_ref).exists():
                    continue
                crop = crop_frame(img, frame["bbox"])
            buf = io.BytesIO()
            crop.save(buf, format="JPEG", quality=85, optimize=True)
            name = f"{slug}/{os.path.splitext(filename)[0]}_{idx}.jpg"
            SketchixSubject.objects.create(
                kind="manga", title=match["title"], series_slug=slug, external_id=str(match["id"]),
                image=ContentFile(buf.getvalue(), name=name), caption=frame.get("caption") or "",
                rank=match["rank"], source_ref=source_ref,
            )
            created += 1
        self.stdout.write(self.style.SUCCESS(f"{created} case(s) traitée(s)"))
```

`upload_to="sketchix/manga/"` + `name="one-piece/000_1.jpg"` donne `sketchix/manga/one-piece/000_1.jpg`.

- [ ] **Step 4: Vérifier** — `pytest tests/api/test_build_sketchix_subjects.py` PASS.

- [ ] **Step 5: Commit** — `feat(sketchix): ingestion MangaZero, la case dominante des series connues`.

---

### Task 5: Notation par style (cibles, bornes, 409) + `--style` du script + `config/`

**Files:**
- Modify: `backend/core/domain/services/sketchix_scoring.py`, `backend/api/animetix/api/games/sketchix.py`, `backend/api/animetix/urls/domains/games_urls.py`, `scripts/sketchix_calibrate.py`
- Test: `tests/core/test_sketchix_scoring.py`, `tests/api/test_sketchix_score_view.py`, `tests/api/test_sketchix_config_view.py`

**Interfaces:**
- Produces (scoring) :

```python
@dataclass(frozen=True)
class Target: encoder: str; collection: Optional[str]; media_type: Optional[str]
TARGETS = {"character": Target("ccip", "character_ccip_space", "Character"),
           "poster":    Target("clip", "unified_clip_space", "Anime"),
           "manga":     Target("clip", None, None)}
BOUNDS: Dict[str, Optional[Tuple[float, float]]] = {"character": (0.55, 0.86), "poster": None, "manga": None}
def is_calibrated(style) -> bool
def calibrated_styles() -> List[str]
class SketchixScoringService:
    def reference_vector(self, style, external_id, image_url=None, image_bytes=None) -> List[float]
    def score_drawing(self, style, png, reference_vec, external_id) -> ScoreResult
```

- Produces (API) : `GET /api/v1/game/sketchix/config/` (AllowAny, `CpuGameAPIView`) → `{"styles": ["character","manga","poster"], "ai_styles": calibrated_styles(), "modes": ["ai","free"]}` ; la vue de score lit `style = room["settings"]["style"]`, répond 409 `« Style non calibré pour la note IA »` si `not is_calibrated(style)` (avant image/quota/solde), et 409 `« Mode gratuit : pas de note IA »` si `room["settings"]["mode"] != "ai"` ; la référence hardcore utilise `subject["original_image"] or subject["image"]` ; pour `manga` la référence vient des octets (`default_storage.open(image_ref)` n'est pas exposé au consumer : le sujet manga porte `image_ref` = nom du fichier storage, voir Task 6) ; `GameplaySession.media_type` = `TARGETS[style].media_type or "MangaPanel"` ; `log_usage(engine=f"{TARGETS[style].encoder}:sketchix")`.

- [ ] **Step 1: Tests qui échouent** — dans `test_sketchix_scoring.py` : remplacer `_service` par une version qui accepte `style` ; tests : `reference_vector("poster", "42", image_url=…)` lit `unified_clip_space`/`Anime:42` sans GPU ; `reference_vector("manga", "7", image_bytes=b"…")` appelle `get_image_embedding(b"…", model_id=ANIME_CLIP_MODEL_ID)` ; `score_drawing("poster", …)` encode le dessin par `get_image_embedding` et cherche le rang dans `unified_clip_space` ; `score_drawing("manga", …)` n'appelle jamais `search_by_vector` (rank None) ; `score_drawing("poster", …)` avec `BOUNDS["poster"] is None` lève `ValueError` ; `is_calibrated`/`calibrated_styles` ; les tests v1 passent avec `style="character"`. Dans `test_sketchix_score_view.py` : salon `settings["style"]="poster"` (non calibré) → 409, `score_drawing` non appelé, solde intact ; `mode="free"` → 409 ; hardcore : `subject={"image":"data:…","original_image":"https://orig"}` → `reference_vector` appelé avec `image_url="https://orig"`. Nouveau `test_sketchix_config_view.py` : anonyme 200, `ai_styles == ["character"]`.

- [ ] **Step 2: Vérifier l'échec.**

- [ ] **Step 3: Implémenter** — ordre exact des contrôles dans la vue (les 409 de mode/style viennent juste après le 403 `cid`, AVANT la fenêtre, l'image, le quota et le solde, donc avant tout coût) :

```python
        settings_ = room.get("settings") or {}
        style = settings_.get("style", "character")
        if settings_.get("mode", "ai") != "ai":
            return Response({"error": "Mode gratuit : pas de note IA."}, status=status.HTTP_409_CONFLICT)
        if not is_calibrated(style):
            return Response({"error": "Style non calibré pour la note IA."}, status=status.HTTP_409_CONFLICT)
        ...
        subject = rnd["subject"]
        ref_key = f"sketchix_ref_{style}_{subject['external_id']}"
        reference = cache.get(ref_key)
        if not reference:
            if subject.get("image_ref"):
                reference = scoring.reference_vector(style, subject["external_id"], image_bytes=read_storage(subject["image_ref"]))
            else:
                reference = scoring.reference_vector(style, subject["external_id"], image_url=subject.get("original_image") or subject["image"])
            cache.set(ref_key, reference, REF_CACHE_TTL)
        result = scoring.score_drawing(style, png, reference, subject["external_id"])
```

(`read_storage` = `default_storage.open(name, "rb").read()`, définie dans la vue ; hardcore : `original_image` est l'URL, `image` la data-URL — jamais encoder la data-URL.) Dans le service, `_encode(style, bytes)` route sur `TARGETS[style].encoder` (`get_character_embedding(bytes)` ou `get_image_embedding(bytes, model_id=ANIME_CLIP_MODEL_ID)`) ; `reference_vector` : si `collection`, `get_vector(collection, vector_key(media_type, external_id))` d'abord ; sinon/absent : `image_bytes` ou `self._fetch("GET", image_url, timeout=15).content` → `_encode` ; `score_drawing` : bornes `BOUNDS[style]` (ValueError si None), rang seulement si `collection`. Vue : voir Interfaces ; `SketchixConfigView(CpuGameAPIView)` + route `game/sketchix/config/` (`name="api_sketchix_config"`), export `__all__`. Script : `--style character|poster|manga` (défaut character) ; pour `clip`, `from adapters.inference.clip_vision import _load_open_clip` puis `_load_open_clip(ANIME_CLIP_MODEL_ID).encode_image(img)` ; le tableau porte le style.

- [ ] **Step 4: Vérifier** — les trois fichiers de test + `tests/api/test_throttles.py` PASS ; mypy sur les modules.

- [ ] **Step 5: Commit** — `feat(sketchix): notation par style, bornes separees, refus d'un style non calibre`.

---

### Task 6: Consumer v2 — sujets par style, hardcore, `vote`, réveils `voting`

**Files:**
- Modify: `backend/api/animetix/consumers/sketchix.py`
- Test: `tests/api/test_sketchix_consumer.py`

**Interfaces:**
- Consumes: Task 1 (`accepts_vote`, `vote_key`, `advance_clock(…, votes)`, `public_state(…, votes)`, `next_wake`), Task 2 (`apply_hardcore`, `to_data_url`), Task 3 (`SketchixSubject.pool`), `safe_http_request`, `default_storage`.
- Produces: `load_votes(room) -> {voter: voted}` ; action `vote {cid}` ; `_pick_subject(style, difficulty, played) -> subject|None` avec `kind` ; sujet manga : `{"kind":"manga","title","external_id","image": <image.url>, "image_ref": <image.name>, "caption"}` ; hardcore : `_harden(subject, seed)` → `image` data-URL, `original_image`, `filters` ; repli sans hardcore + message système `{"user": "système", "text": "Hardcore indisponible pour ce sujet, manche normale."}` ; `broadcast_state` passe `votes` et ajoute `"my_vote": votes.get(cid)` au message.

- [ ] **Step 1: Tests qui échouent** — `catalog` fixture étendue (`load_data("Anime")` → 30 items) ; `mocker.patch.object(sx.SketchixSubject, "pool", …)` pour manga ; tests : `start_round` en `poster` tire dans `Anime` (`kind == "poster"`) ; en `manga` tire dans `pool` (`image_ref` présent, `caption`) ; hardcore : `mocker.patch.object(sx, "fetch_bytes", return_value=<jpeg bytes>)` → `subject["image"].startswith("data:image/jpeg;base64,")`, `original_image` = URL, `filters` non vide ; hardcore avec `fetch_bytes` levant → sujet sans filtre + message système ; `vote` : refusé hors `voting`, pour soi, cid inconnu ; accepté une fois (clé `vote_key`) ; tous ont voté → `results` avec scores = votes ; `broadcast` inclut `my_vote` ; `test_next_wake` en voting arme `voting_until`.

- [ ] **Step 2: Vérifier l'échec.**

- [ ] **Step 3: Implémenter** — ajouter :

```python
def fetch_bytes(url: str) -> bytes:                     # indirection testable
    return safe_http_request("GET", url, timeout=15).content


def read_storage(name: str) -> bytes:
    with default_storage.open(name, "rb") as f:
        return f.read()
```

`load_votes(room)` sur `vote_key(code, idx, cid)` pour les présents ; `receive` charge `votes = await self.load_votes(room)` et passe `votes` à `advance_clock` ; action :

```python
        elif action == "vote":
            target = data.get("cid")
            if (
                sr.accepts_vote(room, t) and target in room["players"] and target != self.cid
                and not await state_adapter.get_state(sr.vote_key(self.room_code, room["round"]["index"], self.cid))
            ):
                await state_adapter.set_state(sr.vote_key(...), target, timeout=sr.ROOM_TTL)
                votes = await self.load_votes(room)
                sr.advance_clock(room, subs, t, votes)
```

`start_round` : `subject = await sync_to_async(self._pick_subject)(style, difficulty, played)` ; si `settings["hardcore"]`, `subject = await sync_to_async(self._harden)(subject, f"{self.room_code}:{index}")` où `_harden` charge les octets (`read_storage(subject["image_ref"])` si `image_ref` sinon `fetch_bytes(subject["image"])`), applique `apply_hardcore`, et rend `{**subject, "image": to_data_url(res), "original_image": subject["image"], "filters": res.filters}` ; toute exception → journal + message système + sujet inchangé. `_pick_subject` : `character` → catalogue `Character` (v1) ; `poster` → catalogue `Anime` même règles (`kind="poster"`) ; `manga` → `SketchixSubject.pool("manga", limit, played)` → `{"kind":"manga", "title": s.title, "external_id": s.external_id, "image": s.image.url, "image_ref": s.image.name, "caption": s.caption}` (choix aléatoire dans le pool). `_wake_at`/`refresh_state`/`disconnect` chargent aussi `votes`. `broadcast_state` : `public = sr.public_state(room, subs, now(), votes)` et `message["my_vote"] = votes.get(cid)`.

- [ ] **Step 4: Vérifier** — `pytest tests/api/test_sketchix_consumer.py tests/core/test_sketchix_room.py` PASS.

- [ ] **Step 5: Commit** — `feat(sketchix): sujets par style, hardcore et vote dans le salon`.

---

### Task 7: Frontend — types, service `config()`, hook `mode`

**Files:**
- Modify: `frontend/src/pages/games/components/sketchix/sketchixTypes.ts`, `frontend/src/features/games/services/sketchixService.ts`, `frontend/src/pages/games/hooks/useSketchixRound.ts`
- Test: `frontend/src/features/games/services/__tests__/sketchixService.test.ts`, `frontend/src/pages/games/hooks/__tests__/useSketchixRound.test.tsx`

**Interfaces:**
- Produces (types) : `SketchixState` + `'voting'` ; `SketchixMode = 'ai' | 'free'` ; `SketchixStyle = 'character' | 'manga' | 'poster'` ; `SketchixSettings` + `mode, style, hardcore: boolean` ; `SketchixSubject { kind: SketchixStyle; title; image; external_id; caption?: string; original_image?: string; filters?: string[] }` (remplace `SketchixCharacter`) ; `SketchixRound.subject`, `voting_until: number | null`, `votes?: Record<string, number>` ; `SketchixHistoryEntry.subject` ; `SketchixRoomState.my_vote?: string | null` ; `SketchixConfig { styles: SketchixStyle[]; ai_styles: SketchixStyle[]; modes: SketchixMode[] }`.
- Produces (service) : `sketchixService.config(): Promise<SketchixConfig>` → `GET /api/v1/game/sketchix/config/`.
- Produces (hook) : nouvel arg `mode: SketchixMode` ; en `'free'`, `submit` fait `sendAction('submit_guest', { thumbnail })` pour tout le monde et n'appelle jamais `score`.

- [ ] **Step 1: Tests qui échouent** — service : `config()` appelle l'URL ; hook : `mode: 'free'` + connecté → `submit_guest`, `score` jamais appelé (puis mutation : retirer la branche `mode === 'free'` doit faire échouer ce test). Mettre à jour la fixture `setup` avec `mode: 'ai'` par défaut.

- [ ] **Step 2: Vérifier l'échec.**

- [ ] **Step 3: Implémenter** — dans `submit` : `if (!isAuthenticated || mode === 'free') { sendAction('submit_guest', { thumbnail }); return; }` ; deps du `useCallback` + `mode`.

- [ ] **Step 4: Vérifier** — tests + `check-types` (les fichiers qui lisent `round.character` cassent : `SketchixRoom.tsx`, `SketchixResults.tsx`, `SketchixReference.tsx`, tests — les corriger ici en `subject`, sans autre changement ; les tests correspondants aussi).

- [ ] **Step 5: Commit** — `feat(sketchix): types v2, config, gratuit sans note`.

---

### Task 8: Page d'avant-partie (`SketchixEntry`) + Room (settings à la connexion, lobby v2, caption)

**Files:**
- Modify: `frontend/src/pages/games/SketchixEntry.tsx` (réécriture), `frontend/src/pages/games/SketchixRoom.tsx`, `frontend/src/pages/games/components/sketchix/SketchixLobbySetup.tsx`, `SketchixReference.tsx`
- Test: `frontend/src/pages/games/__tests__/SketchixEntry.test.tsx` (créé), `SketchixRoom.test.tsx`

**Interfaces:**
- Entry : `useQuery`-less (un `useEffect` + `sketchixService.config()`), état local `{mode, style, hardcore}` ; « IA » désactivé si `!config.ai_styles.includes(style)` avec le texte `t('games.sketchix.entry.uncalibrated', "La note IA n'est pas encore calibrée pour ce style — mode gratuit disponible.")` et bascule automatique sur `free` quand on choisit un style non calibré ; « Créer le salon » → `navigate(`/sketchix/room/${code}/`, { state: { settings } })` ; « Rejoindre » → `navigate(…)` sans state.
- Room : `const initial = (useLocation().state as { settings?: Partial<SketchixSettings> } | null)?.settings` ; un `useEffect` qui, quand `connected && isHost && initial && !sentRef.current`, envoie `sendAction('set_settings', { ...settings, ...initial })` une seule fois ; état `voting` → `SketchixVote` (Task 9) ; `SketchixReference` affiche `subject.caption` sous le titre quand présent (indice) ; en `drawing` hardcore, un bandeau `t('games.sketchix.room.hardcore_hint', "Hardcore : l'image est déformée, devine ce qu'elle cache.")`.
- LobbySetup : trois groupes de boutons (`mode`, `style`, `hardcore` on/off), désactivés si non hôte, `aria-pressed` ; les boutons « IA » grisés pour un style non calibré (`aiStyles` prop).

- [ ] **Step 1: Tests qui échouent** — Entry : rend les trois choix ; choisir « Affiche » (non calibré dans le mock `config`) bascule sur « Gratuit » et grise « IA » ; « Créer » appelle `navigate` avec `state.settings == {mode:'free', style:'poster', hardcore:false}` (mock `useNavigate`) ; « Rejoindre » avec code `abcde` navigue vers `/sketchix/room/ABCDE/` sans state. Room : monté avec `location.state.settings` et `is_host` → `sendAction('set_settings', {...})` une fois (rerender ne renvoie pas) ; non hôte → jamais ; `subject.caption` rendu en drawing ; état `voting` rend `SketchixVote` (mock).

- [ ] **Step 2: Vérifier l'échec.**

- [ ] **Step 3: Implémenter** — Entry en trois sections (`role="group"` + `aria-label`), style visuel des lobbies existants (halftone, `font-manga`), badge Bêta conservé ; Room/LobbySetup/Reference comme décrit.

- [ ] **Step 4: Vérifier** — tests, `check-types`, `lint`.

- [ ] **Step 5: Commit** — `feat(sketchix): page d'avant-partie et reglages v2 dans le salon`.

---

### Task 9: `SketchixVote` + résultats v2 (votes, original + filtres)

**Files:**
- Create: `frontend/src/pages/games/components/sketchix/SketchixVote.tsx`
- Modify: `SketchixResults.tsx`, `SketchixRoom.tsx` (branchement)
- Test: `components/sketchix/__tests__/SketchixVote.test.tsx`, `__tests__/SketchixResults.test.tsx`

**Interfaces:**
- `SketchixVote({ round, players, myId, myVote, serverNow, onVote(cid) })` : galerie des vignettes (`round.submissions[cid].thumbnail`), la mienne non cliquable (`aria-disabled`), un clic → `onVote(cid)` puis tout devient non cliquable ; `SketchixTimer` sur `round.voting_until` (avec `onExpire` no-op — le serveur ferme) ; compteur « N/M ont voté » depuis `round.votes`.
- Results : si `mode === 'free'`, « {score} vote(s) » à la place de « % », pas de badge ; si `subject.original_image`, afficher l'original à côté de l'image filtrée avec `subject.filters` libellés (`t('games.sketchix.filters.<name>', …)` : Pixelisé, Flou, Postérisé, Négatif, Contours, Vrille, Puzzle, Teinte décalée).

- [ ] **Step 1: Tests qui échouent** — Vote : clic sur un autre → `onVote('b')` ; clic sur soi → rien ; après vote, boutons désactivés ; compteur. Results : mode free rend « 2 votes » ; hardcore rend l'original (alt « Image d'origine ») et « Pixelisé + Négatif ».

- [ ] **Step 2–4** : implémenter, vérifier tests + types + lint + garde thème.

- [ ] **Step 5: Commit** — `feat(sketchix): vote entre joueurs et revelation hardcore`.

---

### Task 10: Calibration affiche & manga (proxies) + vérification complète

**Files:**
- Modify: `backend/core/domain/services/sketchix_scoring.py` (`BOUNDS`), `docs/specs/2026-09-12-sketchix-modes-design.md` (§9)

- [ ] **Step 1** : `scripts/sketchix_calibrate.py --style poster` avec : référence = jaquette d'un anime connu (catalogue ou MAL), `--same` = 2 autres jaquettes/visuels du même anime, `--others` = 5 jaquettes d'autres anime, `--sketches` = proxies (contours complet/allégé/grossier, helper de la v1 dans `.superpowers/…/calib/`). Idem `--style manga` avec une case (image locale d'une page MangaZero si disponible, sinon une jaquette de manga en noir et blanc) — si aucune case réelle n'est disponible, ne PAS calibrer `manga` (laisser `None`, l'IA reste refusée pour ce style) et le dire dans §9.
- [ ] **Step 2** : appliquer la règle v1 (FLOOR = médiane des faux ; CEIL = médiane « même sujet » ; écart ≥ 0,15 sinon laisser `None` et rapporter) ; coller les tableaux dans §9 avec la mention « proxies » et le suivi humain.
- [ ] **Step 3** : vérification complète — backend `tests/core tests/api tests/adapters` (≈ 20 min, `-q`), mypy tout l'arbre, ruff, black ; frontend `npm run lint`, `check-types`, `npx vitest run --project unit` (échecs pré-existants de `main` seulement) ; `makemigrations --check` ; `git diff --stat schema.yaml` cohérent.
- [ ] **Step 4: Commit** — `docs(sketchix): calibration affiche/manga sur proxies, bornes v2`.
