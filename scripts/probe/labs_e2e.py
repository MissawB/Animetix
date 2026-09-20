"""Sonde de bout en bout des labos, contre la pile LOCALE.

Frappe le vrai serveur HTTP (même auth, même facturation que le navigateur)
avec de vraies pièces jointes, mesure statut / latence / dBx / VRAM, vérifie
que la réponse porte le champ que la PAGE lit, et écrit un rapport daté.

Verdicts : OK | UNAVAILABLE (503 avec message : honnête) | BROKEN | SKIPPED.

La VRAM est orchestrée par le bail du moteur (`GpuBudget`) : la sonde ne
décharge plus rien entre deux lignes par défaut, et joint au rapport le journal
du bail lu sur `labs/admin/gpu-budget/`. `--release` rétablit l'appel à
`release-models/` après chaque ligne C, pour comparer.

Usage :
  python -m scripts.probe.labs_e2e --dry-run
  python -m scripts.probe.labs_e2e --base http://localhost:8000 [--group C] [--only manga-clean] [--release]
"""

from __future__ import annotations

import argparse
import base64
import dataclasses
import json
import sys
from pathlib import Path
from typing import Any, Callable

from scripts.probe.labs_fixtures import ensure_fixtures

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@dataclasses.dataclass(frozen=True)
class Probe:
    lab: str
    group: str
    route: str
    method: str
    payload: Callable[[dict], tuple[dict, dict]]
    expected_field: str
    needs: tuple[str, ...] = ()


def _png(fx):
    return {}, {
        "image": ("manga_page.png", fx["manga_page.png"].read_bytes(), "image/png")
    }


def _wav(field):
    return lambda fx: (
        {},
        {field: ("voice.wav", fx["voice.wav"].read_bytes(), "audio/wav")},
    )


def _mp4(field, **data):
    return lambda fx: (
        data,
        {field: ("clip.mp4", fx["clip.mp4"].read_bytes(), "video/mp4")},
    )


def _json(**data):
    return lambda fx: (data, {})


def _b64(name: str):
    """Encode une pièce jointe en base64 NU (sans préfixe ``data:...``)."""
    return lambda fx: base64.b64encode(fx[name].read_bytes()).decode("ascii")


PROBES: list[Probe] = [
    # --- A : CPU / données commitées -------------------------------------
    # R6 : la vue lit `function_name` (pas `task`) et rend `test_output`
    # (`kernel_name` n'existe que sur l'action `evolve_dynamic`).
    Probe(
        "compiler",
        "A",
        "singularity-lab/",
        "POST",
        _json(action="compile", function_name="cosine_similarity"),
        "test_output",
    ),
    # R6 : la vue lit `theme` (pas `genre`) et rend `probability` (il n'y a
    # pas de champ `quantum` dans la réponse).
    Probe(
        "quantum",
        "A",
        "singularity-lab/",
        "POST",
        _json(action="quantum", theme="shonen"),
        "probability",
    ),
    Probe(
        "synaptic",
        "A",
        "singularity-lab/",
        "POST",
        _json(action="plasticity", trigger_spikes=[1, 0, 1]),
        "weights",
    ),
    Probe(
        "liquid-nn",
        "A",
        "labs/liquid-nn/",
        "POST",
        _json(signal=[[0.5, 0.2]], dt=0.05),
        "state_history",
    ),
    # Écart trouvé (pas dans R6) : `solve_with_history` rend {questions,
    # utilities, history, final_strategy} -- il n'y a pas de clé `result`.
    # `StrategyLabPage.tsx` lit `result.final_strategy` : c'est le champ pris.
    Probe(
        "strategy",
        "A",
        "cognition/cfr-strategy-lab/",
        "POST",
        _json(iterations=50),
        "final_strategy",
    ),
    # Écart trouvé (hors R6) : `resolve()` ne tolère pas de `?...` dans le
    # chemin (`test_every_probe_route_resolves` rougit sur ces deux routes
    # telles quelles dans la maquette du brief) -- le paramètre de requête
    # passe donc par `payload` (les GET l'utiliseront comme `params=` au
    # contrôleur live de la Tâche 6), et `route` reste le chemin nu.
    Probe("seiyuu", "A", "labs/audio/seiyuu/", "GET", _json(q="a"), "results"),
    Probe(
        "latent-space",
        "A",
        "latent-space/",
        "GET",
        _json(media="anime", type="thematic"),
        "0",
    ),  # liste : premier élément
    # --- B : texte via Ollama ---------------------------------------------
    Probe(
        "tot",
        "B",
        "labs/tot/",
        "POST",
        _json(query="Why is Cowboy Bebop a classic?"),
        "full_tree",
    ),
    Probe(
        "cove",
        "B",
        "cognition/cove-oracle/",
        "POST",
        _json(question="Who directed Akira?"),
        "final_response",
    ),
    Probe(
        "diagnostics",
        "B",
        "labs/diagnostics/",
        "POST",
        _json(prompt="Say hello."),
        "avg_entropy",
    ),
    # R6 : la vue lit `fact`/`media` (pas `theme`, qui n'existe pas côté
    # action `swarm`) et rend `proposal_id`. Écart trouvé (hors R6) :
    # `proposal_id` est niché sous `phases.prepare.proposal_id`, pas au
    # premier niveau de la réponse -- `verdict_for` résout les chemins pointés
    # (R7) pour lire ce champ nichés.
    Probe(
        "swarm",
        "B",
        "singularity-lab/",
        "POST",
        _json(action="swarm", fact="Berserk is a seinen manga", media="Berserk"),
        "phases.prepare.proposal_id",
    ),
    # --- C : gros modèles HF en processus --------------------------------
    Probe(
        "manga-clean",
        "C",
        "labs/manga-lab/clean/",
        "POST",
        _png,
        "image",
        ("manga_page.png",),
    ),
    Probe(
        "manga-translate",
        "C",
        "labs/manga-lab/translate/",
        "POST",
        lambda fx: ({"target_lang": "French"}, _png(fx)[1]),
        "image",
        ("manga_page.png",),
    ),
    # Écart trouvé (hors R6) : `MangaVoiceLabView.post` lit `request.data.get
    # ("image")` / `request.data.get("reference_audio")` -- des CHAÎNES JSON,
    # pas des fichiers `multipart`. DRF ne fusionne pas `request.FILES` dans
    # `request.data` : la version d'origine (pièces jointes en `files=`)
    # envoyait donc `image=None`/`reference_audio=None`, et la vue rendait
    # 400 avant même de facturer. Ici : base64 nu en JSON, comme la vue
    # l'attend.
    Probe(
        "manga-voice",
        "C",
        "labs/manga-voice/",
        "POST",
        # Vue synchrone depuis le 2026-09-19 : un texte (ou une planche lue et
        # traduite) + l'échantillon de voix en multipart, le WAV en retour.
        lambda fx: (
            {"text": "Je ne perdrai pas.", "target_lang": "French"},
            {
                "reference_audio": (
                    "voice.wav",
                    fx["voice.wav"].read_bytes(),
                    "audio/wav",
                )
            },
        ),
        "audio_data",
        ("voice.wav",),
    ),
    Probe(
        "voice-cloning",
        "C",
        "labs/voice-cloning/",
        "POST",
        lambda fx: (
            {"target_text": "Bonjour le multivers."},
            _wav("reference_audio")(fx)[1],
        ),
        "audio_data",
        ("voice.wav",),
    ),
    Probe("s2s", "C", "labs/s2s/", "POST", _wav("audio"), "audio_data", ("voice.wav",)),
    Probe(
        "voice-profile-ingest",
        "C",
        "labs/audio/seiyuu/ingest/",
        "POST",
        _json(
            name="Probe Seiyuu",
            language="japanese",
            youtube_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        ),
        "profile",
    ),
    # Écart trouvé (hors R6) : `SoundscapeGenerationView.post` rend
    # `{"status": "success", "audio_url": ...}` -- il n'y a pas de champ
    # `audio_data` (contrairement à `s2s`/`voice-cloning`, qui eux encodent
    # l'audio en base64 sous cette clé).
    Probe(
        "soundscape",
        "C",
        "labs/soundscape/",
        "POST",
        _mp4("video"),
        "audio_url",
        ("clip.mp4",),
    ),
    Probe(
        "spatial-depth",
        "C",
        "labs/spatial/depth/",
        "POST",
        _png,
        "depth_map",
        ("manga_page.png",),
    ),
    Probe(
        "spatial-3d",
        "C",
        "labs/spatial/generate-3d/",
        "POST",
        lambda fx: ({"title": "Probe"}, _png(fx)[1]),
        "model_url",
        ("manga_page.png",),
    ),
    # Écart trouvé (hors R6) : `reconstruct_dynamic_cinematic_scene` rend
    # {status, frames, viewer_type, metadata} -- il n'y a pas de clé `result`
    # (la vue répond `Response(result)` directement, sans l'envelopper).
    # `CinematicReconstructionPage.tsx` lit `reconstructionResult.frames`.
    Probe(
        "cinematic",
        "C",
        "labs/spatial/cinematic/",
        "POST",
        _mp4("video", title="Probe"),
        "frames",
        ("clip.mp4",),
    ),
    Probe(
        "fatezero",
        "C",
        "labs/video/fatezero/",
        "POST",
        _mp4("video", studio_style="Ufotable"),
        "video_url",
        ("clip.mp4",),
    ),
]


def dry_run(fixtures_dir: Path = FIXTURES_DIR, generate: bool = True) -> list[str]:
    """Valide la table sans rien appeler : routes résolvables, pièces présentes."""
    import django
    from django.apps import apps
    from django.urls import Resolver404, resolve

    if not apps.ready:
        django.setup()
    problems = []
    paths = (
        ensure_fixtures(fixtures_dir)
        if generate
        else {
            n: (fixtures_dir / n if (fixtures_dir / n).exists() else None)
            for n in ("manga_page.png", "voice.wav", "clip.mp4")
        }
    )
    for probe in PROBES:
        try:
            resolve("/api/v1/" + probe.route.split("?")[0])
        except Resolver404:
            problems.append(f"{probe.lab}: route introuvable {probe.route}")
        for need in probe.needs:
            if not paths.get(need):
                problems.append(f"{probe.lab}: piece jointe absente {need}")
    return problems


@dataclasses.dataclass
class Result:
    lab: str
    group: str
    verdict: str
    status: int | None
    latency_s: float
    bx_delta: int | None
    vram_peak_mb: int | None
    detail: str


_MISSING = object()  # sentinelle : distincte de `None`, qui est une valeur JSON valide


def _resolve_path(body, expected_field: str):
    """Descend un chemin pointé (`phases.prepare.proposal_id`) dans `body`.

    Chaque segment est soit une clé de dict, soit un index de liste (convention
    numérique déjà utilisée pour les réponses qui sont des listes au premier
    niveau, ex. `expected_field="0"`). Renvoie `_MISSING` dès qu'un segment ne
    peut pas être suivi (clé absente, index hors bornes, valeur non indexable).
    """
    current = body
    for segment in expected_field.split("."):
        if isinstance(current, list):
            if not segment.isdigit() or int(segment) >= len(current):
                return _MISSING
            current = current[int(segment)]
        elif isinstance(current, dict):
            if segment not in current:
                return _MISSING
            current = current[segment]
        else:
            return _MISSING
    return current


def verdict_for(status: int, body, expected_field: str) -> tuple[str, str]:
    if status == 503:
        msg = body.get("message") if isinstance(body, dict) else None
        return ("UNAVAILABLE", msg) if msg else ("BROKEN", "503 sans message lisible")
    if not 200 <= status < 300:
        err = body.get("error") if isinstance(body, dict) else str(body)[:120]
        return "BROKEN", f"HTTP {status}: {err}"
    value = _resolve_path(body, expected_field)
    present = value is not _MISSING and value not in (None, "", [], {})
    return (
        ("OK", "")
        if present
        else ("BROKEN", f"200 sans le champ `{expected_field}` que la page lit")
    )


def _vram_used_mb() -> int | None:
    import subprocess

    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        ).stdout
        return int(out.strip().splitlines()[0])
    except Exception:
        return None


def _db_is_safe(allow_non_sqlite: bool) -> bool:
    """La sonde crée un utilisateur admin et lui verse 100 000 Bx : sans
    garde-fou, un `.env` qui pointe vers Neon (le `.env` du checkout
    principal le fait) subirait cette écriture en production."""
    from django.db import connection

    return allow_non_sqlite or connection.vendor == "sqlite"


def _prepare_probe_user(username: str, secret: str) -> str:
    """Crée/recharge l'utilisateur de sonde par ORM et renvoie sa clé API brute.

    `is_staff` (pas `is_superuser`) suffit pour `release-models/`
    (`IsAdminUser` ne regarde que `is_staff`). Le tier `pro` et
    `check_api_key` sont exigés par `DeveloperApiKeyAuthentication`
    (`backend/api/animetix/auth.py:241-283`) ; le solde est remonté à
    100 000 Bx pour ne jamais être le facteur limitant d'une passe complète.
    """
    from django.contrib.auth.models import User

    user, _created = User.objects.get_or_create(username=username)
    user.is_staff = True
    user.save()

    profile = user.profile
    profile.tier = "pro"
    profile.wallet_balance = 100_000
    raw = f"ax_pro_{profile.pk}_{secret}"
    profile.set_api_key(raw)
    profile.save()
    return raw


def _balance(base: str, s) -> int | None:
    """Lit le solde courant. Best-effort comme `_vram_used_mb`/`_unload_ollama` :
    une panne serveur pendant une ligne C ne doit pas faire perdre les
    resultats deja mesures (`run()` continue avec `bx_delta = None`)."""
    try:
        r = s.get(f"{base}/api/v1/auth/me/", timeout=30)
    except Exception as e:
        print(f"auth/me: {e}")
        return None
    if not r.ok:
        print(f"auth/me: HTTP {r.status_code}")
        return None
    return r.json().get("wallet_balance")


def _release(base: str, s) -> None:
    """Decharge les modeles. Best-effort : ne doit jamais interrompre `run()`."""
    try:
        r = s.post(f"{base}/api/v1/labs/admin/release-models/", timeout=120)
    except Exception as e:
        print(f"release-models: {e}")
        return
    if not r.ok:
        print(f"release-models: HTTP {r.status_code}")


def _gpu_budget(base: str, s) -> dict | None:
    """Lit le journal du bail VRAM. Best-effort comme `_release` : toute erreur
    (endpoint absent, serveur tombé, corps illisible) rend `None` et le rapport
    le dit, sans faire perdre les résultats."""
    try:
        r = s.get(f"{base}/api/v1/labs/admin/gpu-budget/", timeout=30)
        if not r.ok:
            print(f"gpu-budget: HTTP {r.status_code}")
            return None
        return r.json()
    except Exception as e:
        print(f"gpu-budget: {e}")
        return None


def _read_outcome(r) -> tuple[int, Any]:
    """Statut et corps d'une réponse — JSON, ou l'événement `result` d'un appel
    long en flux (`@long_call`, demandé par `--stream`) : le transport est 200,
    le verdict est dans l'événement."""
    ctype = getattr(r, "headers", {}).get("content-type", "")
    if not ctype.startswith("text/event-stream"):
        return r.status_code, (r.json() if r.content else {})
    # Sans charset annoncé, `requests` devine latin-1 : le flux est en UTF-8.
    for block in r.content.decode("utf-8", errors="replace").split("\n\n"):
        lines = block.splitlines()
        if any(line.strip() == "event: result" for line in lines):
            data = "".join(
                line[5:].lstrip() for line in lines if line.startswith("data:")
            )
            outcome = json.loads(data)
            return int(outcome["status"]), outcome.get("body") or {}
    return 0, {"error": "flux termine sans evenement result"}


def run(base, s, probes, fixtures, release: bool = False) -> list[Result]:
    """Lance les lignes dans l'ordre. `release` (défaut désactivé) rappelle
    `release-models/` après chaque ligne C : le bail du moteur évince lui-même
    ce qui ne tient pas, la sonde n'a plus à décharger entre deux lignes."""
    import time

    results = []
    for p in probes:
        if any(not fixtures.get(n) for n in p.needs):
            results.append(
                Result(
                    p.lab,
                    p.group,
                    "SKIPPED",
                    None,
                    0.0,
                    None,
                    None,
                    "piece jointe absente",
                )
            )
            continue
        try:
            data, files = p.payload(fixtures)
            before, vram0 = _balance(base, s), _vram_used_mb()
            t0 = time.perf_counter()
            try:
                if p.method == "GET":
                    r = s.request(
                        p.method,
                        f"{base}/api/v1/{p.route}",
                        params=data or None,
                        timeout=900,
                    )
                elif files:
                    r = s.request(
                        p.method,
                        f"{base}/api/v1/{p.route}",
                        data=data or None,
                        files=files,
                        timeout=900,
                    )
                else:
                    r = s.request(
                        p.method,
                        f"{base}/api/v1/{p.route}",
                        json=data or None,
                        timeout=900,
                    )
                status, body = _read_outcome(r)
            except Exception as e:  # serveur tombé, timeout
                status, body = None, {"error": str(e)}
            latency = time.perf_counter() - t0
            vram1 = _vram_used_mb()
            after = _balance(base, s)
            verdict, detail = (
                verdict_for(status, body, p.expected_field)
                if status
                else ("BROKEN", body["error"])
            )
            result = Result(
                p.lab,
                p.group,
                verdict,
                status,
                round(latency, 1),
                None if before is None or after is None else after - before,
                (
                    max(v for v in (vram0, vram1) if v is not None)
                    if (vram0 or vram1)
                    else None
                ),
                detail,
            )
        except Exception as e:
            # Filet de sécurité : une panne inattendue (ex. `_balance` qui
            # remonte une exception malgré sa propre garde) ne doit pas
            # avorter le script avant `write_report` -- on perd cette ligne,
            # pas toutes les précédentes.
            result = Result(p.lab, p.group, "BROKEN", None, 0.0, None, None, str(e))
        results.append(result)
        print(
            f"{p.lab:22} {result.verdict:12} {result.status} "
            f"{result.latency_s:6.1f}s  {result.detail}"
        )
        if p.group == "C" and release:
            _release(base, s)
    return results


def _lease_section(gpu_budget: dict | None) -> list[str]:
    """Section « Journal du bail » : ce que le bail a chargé et évincé.

    `None` = l'endpoint n'a pas répondu ; un journal vide = bail no-op (pas de
    CUDA). Les deux cas sont écrits en clair plutôt qu'en tableau vide."""
    import datetime

    if gpu_budget is None:
        return ["", "Journal du bail : indisponible (endpoint absent ou erreur)"]
    journal = gpu_budget.get("journal") or []
    if not journal:
        return ["", "Journal du bail : vide (bail no-op, pas de CUDA)"]
    lines = [
        "",
        "## Journal du bail",
        "",
        "| heure | événement | capacité | VRAM libre (Mo) |",
        "|---|---|---|---|",
    ]
    for entry in journal:
        heure = datetime.datetime.fromtimestamp(entry["t"]).strftime("%H:%M:%S")
        free = entry.get("free_mb")
        lines.append(
            f"| {heure} | {entry.get('event', '-')} | {entry.get('capability', '-')} | "
            f"{free if free is not None else '-'} |"
        )
    residents = gpu_budget.get("residents") or []
    lines += ["", f"Résidents à la fin : {', '.join(residents) if residents else '-'}"]
    return lines


def write_report(
    results: list[Result], env: dict, path: Path, gpu_budget: dict | None = None
) -> None:
    import datetime

    lines = (
        [
            f"# Labos — preuve locale de bout en bout ({datetime.date.today().isoformat()})",
            "",
            "**Ce que `OK` veut dire** : la chaine route -> service -> moteur -> reponse "
            "fonctionne ET la reponse porte le champ que la page lit. La qualite des "
            "modeles de substitution n est pas evaluee. `UNAVAILABLE` = 503 avec message "
            "lisible (honnete). `BROKEN` = 500, 4xx inattendu, ou 200 sans le champ.",
            "",
            "## Environnement",
            "",
        ]
        + [f"- `{k}` : {v}" for k, v in env.items()]
        + [
            "",
            "## Resultats",
            "",
            "| lab | groupe | verdict | HTTP | latence (s) | dBx | VRAM pic (Mo) | detail |",
            "|---|---|---|---|---|---|---|---|",
        ]
    )
    for r in results:
        lines.append(
            f"| {r.lab} | {r.group} | {r.verdict} | {r.status or '-'} | {r.latency_s} | "
            f"{r.bx_delta if r.bx_delta is not None else '-'} | {r.vram_peak_mb or '-'} | {r.detail} |"
        )
    lines += _lease_section(gpu_budget)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _collect_env() -> dict:
    """Rassemble le contexte matériel/logiciel à consigner dans le rapport."""
    import os
    import subprocess

    env: dict[str, str] = {}
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        ).stdout
        env["gpu"] = out.strip().splitlines()[0] if out.strip() else "aucun"
    except Exception:
        env["gpu"] = "aucun (nvidia-smi indisponible)"

    for var in (
        "LLM_MODEL_NAME",
        "LOCAL_VLM_MODEL_ID",
        "LOCAL_VIDEO_VLM_MODEL_ID",
        "LOCAL_DIFFUSION_MODEL",
    ):
        env[var] = os.environ.get(var, "(non defini)")

    for pkg in ("torch", "transformers", "diffusers"):
        try:
            mod = __import__(pkg)
            env[pkg] = getattr(mod, "__version__", "?")
        except Exception:
            env[pkg] = "(non installe)"

    try:
        import subprocess as _sp

        env["commit"] = _sp.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
            cwd=str(Path(__file__).resolve().parent),
        ).stdout.strip()
    except Exception:
        env["commit"] = "?"

    return env


def _setup_django_outside_pytest() -> None:
    """Prépare `sys.path`/`DJANGO_SETTINGS_MODULE` comme `backend/api/manage.py`.

    Sous pytest, `pytest.ini` (`pythonpath`) et `django.setup()` implicite du
    plugin `pytest-django` font déjà le travail -- cette fonction ne sert que
    pour `python -m scripts.probe.labs_e2e`, lancé hors pytest.
    """
    import os

    project_root = Path(__file__).resolve().parent.parent.parent
    backend_path = project_root / "backend"
    api_path = backend_path / "api"

    for p in (str(project_root), str(backend_path), str(api_path)):
        if p not in sys.path:
            sys.path.insert(0, p)

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "animetix_project.settings")


def select_probes(
    probes: list[Probe], groups: list[str], only: list[str]
) -> list[Probe]:
    """Filtre cumulatif : les groupes demandés (tous si aucun), puis les labs
    nommés (tous si aucun). `--group A --group B` lance A ET B."""
    kept = [p for p in probes if not groups or p.group in groups]
    return [p for p in kept if not only or p.lab in only]


def main(argv: list[str] | None = None) -> int:
    """CLI de la sonde des labos.

    `--dry-run` : valide la table (routes résolvables, pièces jointes
    présentes) sans toucher au serveur.

    Refuse (code 2) si la base n'est pas sqlite, sauf `--allow-non-sqlite-db` :
    la sonde crée un admin et verse 100 000 Bx, et le `.env` du checkout
    principal porte la `DATABASE_URL` de production.

    Mode live (défaut) : prépare un utilisateur de sonde par ORM (clé API
    développeur `ax_pro_<profile_id>_<secret>`, tier pro, solde remis à
    100 000 Bx, `is_staff` pour les routes `labs/admin/`), lance les lignes
    de `PROBES` retenues (`--group {A,B,C}`, `--only <lab>` répétable) contre
    `--base` (défaut `http://localhost:8000`) en laissant le bail VRAM du
    moteur charger et évincer (`--release` rappelle `release-models/` après
    chaque ligne C, pour comparer), lit le journal du bail sur
    `labs/admin/gpu-budget/` et écrit un rapport markdown dans `--report`
    (défaut `docs/analysis/<date>-labs-local-e2e.md`). `--user`/`--secret`
    contrôlent l'identité et la clé de la sonde ; sans `--secret`, un secret
    est généré et affiché (`secret genere : <value>`) pour pouvoir relancer.
    """
    parser = argparse.ArgumentParser(description="Sonde de bout en bout des labos")
    parser.add_argument(
        "--dry-run", action="store_true", help="Valide la table sans appeler le serveur"
    )
    parser.add_argument(
        "--base", default="http://localhost:8000", help="URL du serveur local"
    )
    parser.add_argument(
        "--group",
        action="append",
        default=[],
        choices=("A", "B", "C"),
        help="Ne lancer que ce(s) groupe(s) (répétable : --group A --group B)",
    )
    parser.add_argument(
        "--only",
        action="append",
        default=[],
        help="Ne lancer que ce(s) lab(s) (répétable)",
    )
    parser.add_argument(
        "--release",
        action="store_true",
        help="Décharger les modèles HF après chaque ligne C (défaut : le bail "
        "VRAM du moteur orchestre seul)",
    )
    parser.add_argument("--user", default="probe", help="Nom d'utilisateur de la sonde")
    parser.add_argument(
        "--stream",
        action="store_true",
        help="Demander l'appel long en flux (Accept: text/event-stream) : "
        "le chemin des pages, qui passe sous la coupure du domaine",
    )
    parser.add_argument(
        "--secret",
        default=None,
        help="Secret de la clé API de la sonde (défaut : généré et affiché)",
    )
    parser.add_argument(
        "--allow-non-sqlite-db",
        action="store_true",
        help="Autorise la sonde à tourner sur une base non-sqlite (dangereux : "
        "elle crée un admin et verse 100 000 Bx)",
    )
    parser.add_argument(
        "--report",
        default=None,
        help="Chemin du rapport (défaut : docs/analysis/<date>-labs-local-e2e.md)",
    )
    args = parser.parse_args(argv)

    _setup_django_outside_pytest()

    if args.dry_run:
        problems = dry_run()
        for p in problems:
            print(p)

        # `clip.mp4` peut manquer légitimement (imageio/numpy absents) : ce n'est
        # pas un échec de la sonde elle-même.
        blocking = [p for p in problems if "clip.mp4" not in p]
        return 1 if blocking else 0

    import datetime
    import secrets

    import django
    import requests
    from django.apps import apps
    from django.db import connection

    if not apps.ready:
        django.setup()

    if not _db_is_safe(args.allow_non_sqlite_db):
        print(
            f"refuse : la base n'est pas sqlite (vendor={connection.vendor}). "
            "La sonde crée un admin et verse 100 000 Bx -- relancez avec "
            "--allow-non-sqlite-db si c'est bien voulu.",
            file=sys.stderr,
        )
        return 2

    fixtures = ensure_fixtures(FIXTURES_DIR)

    probes = select_probes(PROBES, groups=args.group, only=args.only)

    secret = args.secret
    if secret is None:
        secret = secrets.token_urlsafe(24)
        print(f"secret genere : {secret}")

    raw_key = _prepare_probe_user(args.user, secret)
    session = requests.Session()
    session.headers["X-API-Key"] = raw_key
    if args.stream:
        session.headers["Accept"] = "text/event-stream, application/json;q=0.9"

    results = run(args.base, session, probes, fixtures, release=args.release)
    gpu_budget = _gpu_budget(args.base, session)

    report_path = (
        Path(args.report)
        if args.report
        else Path("docs/analysis")
        / f"{datetime.date.today().isoformat()}-labs-local-e2e.md"
    )
    report_path.parent.mkdir(parents=True, exist_ok=True)
    write_report(results, _collect_env(), report_path, gpu_budget=gpu_budget)
    print(f"rapport ecrit : {report_path}")

    return 1 if any(r.verdict == "BROKEN" for r in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
