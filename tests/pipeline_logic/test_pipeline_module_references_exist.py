"""Les workflows ne doivent importer que des modules qui existent.

``run_daily_maintenance_workflow`` importait ``mlops.distillation`` et
``evaluation_metrics.py`` importait ``pipeline.mlops.evaluation_metrics_evaluator``
-- deux modules **absents du depot**. Chaque nuit, ces etapes ne pouvaient que
lever ImportError, se faire avaler par le ``try/except`` du workflow, et
journaliser une traceback. Constate en prod le 2026-08-11.

Aucun test ne le voyait, et pour une raison instructive :
``test_pipeline_tasks.py`` injecte un ``MagicMock`` nomme ``distillation`` dans
``sys.modules``. Le test **fabrique le module manquant**, donc il passe
precisement dans le cas ou la prod echoue. Un mock qui repond a n'importe quel
nom ne prouve pas que le cablage existe -- il le simule.

D'ou ce garde, qui ne demande rien aux mocks : il lit les imports dans la
source et verifie le fichier sur le disque.
"""

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
PIPELINE = ROOT / "backend" / "pipeline"
WORKFLOWS = ROOT / "backend" / "api" / "animetix" / "tasks" / "pipeline_tasks.py"

# Les paquets de `backend/pipeline/`, importables soit `from mlops import x`
# (le repertoire est sur le sys.path) soit `from pipeline.mlops.x import ...`.
PIPELINE_PACKAGES = ("mlops", "evaluation", "characters", "actors")

IMPORT_PATTERN = re.compile(
    r"^\s*from\s+(?:pipeline\.)?(" + "|".join(PIPELINE_PACKAGES) + r")"
    r"(?:\.(\w+))?\s+import\s+([^\n#]+)",
    re.MULTILINE,
)


def _referenced_modules():
    """(fichier source, paquet, module) pour chaque import de pipeline."""
    sources = list(PIPELINE.rglob("*.py")) + [WORKFLOWS]
    for source in sources:
        text = source.read_text(encoding="utf-8", errors="replace")
        for package, submodule, imported in IMPORT_PATTERN.findall(text):
            if submodule:
                candidates = [submodule]
            else:
                candidates = [n.strip().split(" as ")[0] for n in imported.split(",")]
            for name in candidates:
                if name and name.isidentifier():
                    yield source.relative_to(ROOT).as_posix(), package, name


def test_every_imported_pipeline_module_exists_on_disk():
    missing = []
    for source, package, module in _referenced_modules():
        target = PIPELINE / package / module
        if not target.with_suffix(".py").exists() and not target.is_dir():
            missing.append(f"{source} importe {package}.{module} (introuvable)")

    assert not missing, "reference(s) morte(s) :\n  " + "\n  ".join(
        sorted(set(missing))
    )
