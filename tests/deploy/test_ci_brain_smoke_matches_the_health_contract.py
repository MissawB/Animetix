"""Le canari de `deploy-brain-to-prod` doit asserter ce que /health rend VRAIMENT.

Depuis l'extraction du LLM (2026-08-26), `animetix-brain` ne sert plus de
modèle de texte et son /health ne porte plus de clé `models`. Le garde de la CI
continuait pourtant à faire
`jq -e '.models | map(.name) | index($t) != null'` : l'assertion échouait sur
CHAQUE déploiement du brain, avant le basculement de trafic -- le brain devenait
tout simplement indéployable, sans qu'aucun test ne le voie.

L'assertion « le tag servi est registré » n'a pas disparu : elle DÉMÉNAGE dans
`scripts/deploy/gcp/deploy_llm.py`, là où le texte est effectivement servi
(`test_deploy_llm.py`).
"""

import pathlib
import re

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
CI = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text("utf-8"))


def _brain_smoke_step() -> str:
    job = CI["jobs"]["deploy-brain-to-prod"]
    for step in job["steps"]:
        if step.get("name", "").startswith("Smoke-test"):
            return step["run"]
    raise AssertionError("deploy-brain-to-prod n'a plus d'étape de smoke test")


def test_the_brain_smoke_no_longer_asserts_a_model_list():
    run = _brain_smoke_step()
    assert ".models" not in run, (
        "le /health du brain ne porte plus de clé `models` : cette assertion "
        "échoue à chaque déploiement et bloque le basculement de trafic"
    )


def test_the_brain_smoke_no_longer_reads_model_tags_from_the_code():
    run = _brain_smoke_step()
    for tag_var in ("LLM_OLLAMA_MODEL", "GUARDRAIL_OLLAMA_MODEL"):
        assert tag_var not in run, (
            f"{tag_var} n'est plus servi par le brain : le lire ici ne peut "
            "produire qu'une assertion impossible à satisfaire"
        )


def test_the_brain_smoke_asserts_the_role_it_actually_advertises():
    """Une simple joignabilité HTTP ne suffit pas -- c'est elle qui a promu une
    révision morte pendant six semaines. Ce que le brain PEUT prouver
    aujourd'hui, c'est son rôle : un /health qui ne dit pas « vision » est une
    image qui n'est pas celle qu'on croit déployer."""
    run = _brain_smoke_step()
    assert re.search(r"\.role", run), "le canari doit lire `.role` dans le corps"
    assert "vision" in run
