"""Sonde de bout en bout des labos, contre la pile LOCALE.

Frappe le vrai serveur HTTP (même auth, même facturation que le navigateur)
avec de vraies pièces jointes, mesure statut / latence / dBx / VRAM, vérifie
que la réponse porte le champ que la PAGE lit, et écrit un rapport daté.

Verdicts : OK | UNAVAILABLE (503 avec message : honnête) | BROKEN | SKIPPED.

Usage :
  python -m scripts.probe.labs_e2e --dry-run
  python -m scripts.probe.labs_e2e --base http://localhost:8000 [--group C] [--only manga-clean] [--no-release]
"""

from __future__ import annotations

import argparse
import base64
import dataclasses
import sys
from pathlib import Path
from typing import Callable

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
    # premier niveau de la réponse -- à vérifier au moment du contrôleur live
    # (Tâche 6) : un simple `.get("proposal_id")` échouerait.
    Probe(
        "swarm",
        "B",
        "singularity-lab/",
        "POST",
        _json(action="swarm", fact="Berserk is a seinen manga", media="Berserk"),
        "proposal_id",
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
        lambda fx: (
            {
                "target_lang": "French",
                "image": _b64("manga_page.png")(fx),
                "reference_audio": _b64("voice.wav")(fx),
            },
            {},
        ),
        "task_id",
        ("manga_page.png", "voice.wav"),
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


def main(argv: list[str] | None = None) -> int:
    """CLI minimale : seule `--dry-run` est supportée à ce stade (Tâche 6 ajoute la mesure live)."""
    parser = argparse.ArgumentParser(description="Sonde de bout en bout des labos")
    parser.add_argument(
        "--dry-run", action="store_true", help="Valide la table sans appeler le serveur"
    )
    args = parser.parse_args(argv)

    if not args.dry_run:
        parser.error(
            "seul --dry-run est supporté pour l'instant (la mesure live vient en Tâche 6)"
        )

    _setup_django_outside_pytest()
    problems = dry_run()
    for p in problems:
        print(p)

    # `clip.mp4` peut manquer légitimement (imageio/numpy absents) : ce n'est
    # pas un échec de la sonde elle-même.
    blocking = [p for p in problems if "clip.mp4" not in p]
    return 1 if blocking else 0


if __name__ == "__main__":
    raise SystemExit(main())
