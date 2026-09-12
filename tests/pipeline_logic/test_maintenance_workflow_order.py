"""La carte du monde ne fait plus partie de la maintenance planifiee.

Historique : ce garde imposait que ``generate_world_map`` soit l'etape 0 du
workflow ``run_daily_maintenance_workflow`` (avant les etapes qui OOM-killent
le process, mesure le 2026-08-11). Depuis le 2026-09-12 la carte n'y est plus
du tout, par decision : le graphe ne change qu'a un ``sync_graph`` (manuel,
rare), et regenerer la carte a chaque passage du job reveillait le brain L4
pour ~3 min et 16 appels LLM, pour reproduire la meme carte. Elle est
regeneree la ou le graphe change : a la fin de ``sync_graph``.

Le garde lit la source, seul angle possible sans executer le workflow, qui
importe torch et consorts.
"""

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / "backend" / "api" / "animetix" / "tasks" / "pipeline_tasks.py"


def _maintenance_workflow_source():
    source = WORKFLOW.read_text(encoding="utf-8")
    start = source.index("def run_daily_maintenance_workflow(")
    end = source.index("\ndef ", start + 1)
    return source[start:end]


def test_the_maintenance_workflow_no_longer_regenerates_the_world_map():
    body = _maintenance_workflow_source()
    assert "generate_world_map" not in body, (
        "la carte du monde ne se regenere qu'apres un sync_graph : la remettre "
        "dans la maintenance planifiee reveille le brain L4 a chaque passage "
        "pour reproduire la meme carte (decision du 2026-09-12)"
    )
