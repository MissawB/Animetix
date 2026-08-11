"""La carte du monde doit être produite avant les étapes qui tuent le process.

``run_daily_maintenance_workflow`` enchaîne 8 étapes, chacune dans un
``try/except`` qui avale son exception — ce qui donne l'illusion qu'aucune
étape ne peut empêcher les suivantes. C'est faux pour un **SIGKILL** : mesuré
le 2026-08-11, le job ``animetix-maintenance-mlops`` se fait tuer par l'OOM
killer (``Container terminated on signal 9``, conteneur de 4 Gio) avant
d'atteindre l'étape 8. Conséquences vérifiées sur 30 jours de logs :

- ``Generating the Lore World Map`` n'apparaît **pas une seule fois** ;
- ``Daily Maintenance Workflow Finished`` non plus.

Or ``generate_world_map`` n'est appelé que là, et ``/graph/map/`` ne fait que
lire le cache qu'il remplit (cf. ``animetix/api/graph.py``). La carte servie en
production n'a donc pas été régénérée depuis au moins un mois.

Un ``try/except`` ne protège pas d'un SIGKILL : **l'ordre est la seule
protection**. D'où ce garde, qui lit l'ordre dans la source — le seul angle
possible sans exécuter le workflow, qui importe torch et consorts.
"""

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / "backend" / "api" / "animetix" / "tasks" / "pipeline_tasks.py"


def _maintenance_workflow_source():
    source = WORKFLOW.read_text(encoding="utf-8")
    start = source.index("def run_daily_maintenance_workflow(")
    end = source.index("\ndef ", start + 1)
    return source[start:end]


def test_world_map_is_generated_before_the_heavy_ml_steps():
    body = _maintenance_workflow_source()

    world_map = body.index("generate_world_map")
    heavy_steps = {
        "train_expert_model": body.index("train_expert_model"),
        "regression_benchmark": body.index("regression_benchmark"),
    }

    for name, position in heavy_steps.items():
        assert world_map < position, (
            f"'{name}' precede la generation de la carte du monde : un OOM a "
            "cette etape (constate en prod) tue le process et la carte n'est "
            "jamais produite"
        )


def test_world_map_step_is_still_guarded():
    """Le déplacer ne doit pas le sortir de son ``try/except``."""
    body = _maintenance_workflow_source()
    guarded = re.search(
        r"try:.{0,400}?generate_world_map.{0,200}?except Exception",
        body,
        re.DOTALL,
    )
    assert guarded, "la generation de la carte doit rester dans un try/except"
