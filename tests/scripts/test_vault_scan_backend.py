from pathlib import Path

from scripts.vault.scan_backend import scanner_backend


def _depot(tmp_path: Path) -> Path:
    fichiers = {
        "backend/core/domain/game.py": "from adapters.inference import moteur\n",
        "backend/core/ports/__init__.py": "",
        "backend/adapters/inference/moteur.py": "import os\nfrom core.ports import Port\nimport adapters\n",
        "backend/adapters/inference/__pycache__/moteur.cpython-312.pyc": "binaire",
        "backend/api/animetix/api/explore.py": "from ..containers import Container\n",
        "backend/api/animetix/containers/__init__.py": "",
        "backend/api/animetix/migrations/0001_initial.py": "import django\n",
        "backend/core/casse.py": "def (\n",
        # backend/adapters ne contient aucun .py directement : seul
        # backend/adapters/inference/ existe, donc "backend/adapters" est un prefixe
        # indexable mais sans note associee, ce qui cree une arete morte si non elagee.
        "backend/core/domain/jeux/classique.py": "from core.domain import regles\n",
    }
    for chemin, contenu in fichiers.items():
        cible = tmp_path / chemin
        cible.parent.mkdir(parents=True, exist_ok=True)
        cible.write_text(contenu, encoding="utf-8", newline="\n")
    return tmp_path


def test_un_paquet_par_repertoire(tmp_path):
    paquets = scanner_backend(_depot(tmp_path))
    assert "backend/core/domain" in paquets
    assert "backend/adapters/inference" in paquets


def test_pycache_et_migrations_sont_ignores(tmp_path):
    paquets = scanner_backend(_depot(tmp_path))
    assert "backend/adapters/inference/__pycache__" not in paquets
    assert "backend/api/animetix/migrations" not in paquets


def test_import_absolu_sans_prefixe_backend(tmp_path):
    paquets = scanner_backend(_depot(tmp_path))
    assert "backend/adapters/inference" in paquets["backend/core/domain"].imports_out


def test_les_aretes_inverses_sont_calculees(tmp_path):
    paquets = scanner_backend(_depot(tmp_path))
    assert "backend/core/domain" in paquets["backend/adapters/inference"].imports_in


def test_import_relatif_remontant(tmp_path):
    paquets = scanner_backend(_depot(tmp_path))
    assert (
        "backend/api/animetix/containers"
        in paquets["backend/api/animetix/api"].imports_out
    )


def test_import_externe_ignore(tmp_path):
    paquets = scanner_backend(_depot(tmp_path))
    assert not any(
        a.startswith("os") for a in paquets["backend/adapters/inference"].imports_out
    )


def test_un_fichier_illisible_ne_fait_pas_planter(tmp_path):
    paquets = scanner_backend(_depot(tmp_path))
    assert "backend/core" in paquets


def test_les_lignes_sont_comptees(tmp_path):
    paquets = scanner_backend(_depot(tmp_path))
    fichier = paquets["backend/core/domain"].files[0]
    assert fichier.path == "backend/core/domain/game.py"
    assert fichier.loc == 1


def test_pas_d_arete_vers_soi_meme(tmp_path):
    paquets = scanner_backend(_depot(tmp_path))
    for cle, paquet in paquets.items():
        assert cle not in paquet.imports_out


def test_aucune_arete_ne_pointe_vers_un_paquet_sans_note(tmp_path):
    """Garde-fou : chaque cle sortante doit avoir sa propre note generee."""
    paquets = scanner_backend(_depot(tmp_path))
    for paquet in paquets.values():
        assert paquet.imports_out <= paquets.keys()
