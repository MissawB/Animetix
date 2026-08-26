"""Le déploiement du LLM est MANUEL et doit le rester.

La CI ne construit que le web. Un `deploy_llm` branché sur un push donnerait un
workflow vert et une image jamais reconstruite -- le motif exact qui a laissé
une dépendance manquante en prod pendant des semaines.
"""

import pathlib
import re

SCRIPT = (
    pathlib.Path(__file__).resolve().parents[2]
    / "scripts"
    / "deploy"
    / "gcp"
    / "deploy_llm.py"
).read_text(encoding="utf-8")


def test_builds_only_the_llm_target():
    assert "_BUILD_TARGET=llm" in SCRIPT, (
        "sans substitution explicite, `builds submit` retomberait sur le target "
        "`all` et reconstruirait web + brain + dataflow"
    )


def test_passes_the_gpu_flags_from_the_manifest():
    for flag in ("--gpu=", "--gpu-type=", "--cpu=", "--memory="):
        assert flag in SCRIPT
    assert (
        "--no-cpu-throttling" in SCRIPT
    ), "sans ça le CPU est bridé hors requête et le warm-up du modèle traîne"


def test_reads_its_sizing_from_the_manifest_not_from_literals():
    """Un chiffre en dur ici dériverait de deployments.yaml sans que rien ne le
    signale, et le budget VRAM se déciderait à deux endroits."""
    assert "llm_config['gpu']" in SCRIPT or 'llm_config["gpu"]' in SCRIPT
    assert not re.search(r"--gpu-type=nvidia-l4", SCRIPT)


def test_is_not_wired_into_ci():
    workflows = pathlib.Path(__file__).resolve().parents[2] / ".github" / "workflows"
    for wf in workflows.glob("*.yml"):
        assert "deploy_llm" not in wf.read_text(
            encoding="utf-8"
        ), f"{wf.name} référence deploy_llm : le déploiement GPU reste manuel"
