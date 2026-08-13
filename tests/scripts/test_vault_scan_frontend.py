from pathlib import Path

from scripts.vault.scan_frontend import _resoudre, scanner_frontend


def _depot(tmp_path: Path) -> Path:
    fichiers = {
        "frontend/src/features/manga-reader/index.ts": (
            "export { MangaReader } from './components/MangaReader';\n"
            "import { useBx } from '../../hooks/useBx';\n"
            "import axios from 'axios';\n"
            "import './styles/lecteur.css';\n"
            "import { aide } from './__tests__/aide';\n"
        ),
        "frontend/src/features/manga-reader/components/MangaReader.tsx": "export const MangaReader = () => null;\n",
        "frontend/src/hooks/useBx.ts": "export const useBx = () => 0;\n",
        "frontend/src/features/manga-reader/index.test.ts": "import './index';\n",
        "frontend/src/features/manga-reader/__tests__/a.tsx": "import '../index';\n",
        "frontend/src/features/manga-reader/__tests__/aide.ts": "export const aide = () => 0;\n",
        "frontend/node_modules/paquet/index.ts": "export {};\n",
        # Un asset relatif reel : ne doit creer ni paquet ni arete.
        "frontend/src/features/manga-reader/styles/lecteur.css": ".a{}\n",
    }
    for chemin, contenu in fichiers.items():
        cible = tmp_path / chemin
        cible.parent.mkdir(parents=True, exist_ok=True)
        cible.write_text(contenu, encoding="utf-8", newline="\n")
    return tmp_path


def test_un_paquet_par_repertoire(tmp_path):
    paquets = scanner_frontend(_depot(tmp_path))
    assert "frontend/src/features/manga-reader" in paquets
    assert "frontend/src/hooks" in paquets


def test_import_relatif_vers_un_sous_dossier(tmp_path):
    paquets = scanner_frontend(_depot(tmp_path))
    sortantes = paquets["frontend/src/features/manga-reader"].imports_out
    assert "frontend/src/features/manga-reader/components" in sortantes


def test_import_relatif_remontant(tmp_path):
    paquets = scanner_frontend(_depot(tmp_path))
    assert (
        "frontend/src/hooks"
        in paquets["frontend/src/features/manga-reader"].imports_out
    )


def test_dependance_npm_ignoree(tmp_path):
    paquets = scanner_frontend(_depot(tmp_path))
    assert not any(
        "axios" in a for a in paquets["frontend/src/features/manga-reader"].imports_out
    )


def test_node_modules_et_tests_exclus(tmp_path):
    paquets = scanner_frontend(_depot(tmp_path))
    assert "frontend/node_modules/paquet" not in paquets
    assert "frontend/src/features/manga-reader/__tests__" not in paquets
    chemins = [f.path for f in paquets["frontend/src/features/manga-reader"].files]
    assert "frontend/src/features/manga-reader/index.test.ts" not in chemins


def test_les_aretes_inverses_sont_calculees(tmp_path):
    paquets = scanner_frontend(_depot(tmp_path))
    assert (
        "frontend/src/features/manga-reader" in paquets["frontend/src/hooks"].imports_in
    )


def test_la_couche_est_frontend(tmp_path):
    paquets = scanner_frontend(_depot(tmp_path))
    assert paquets["frontend/src/hooks"].kind == "frontend"


def test_un_asset_non_typescript_ne_resout_pas(tmp_path):
    """Le motif d'import attrape './x.css' : _resoudre doit le refuser."""
    racine = _depot(tmp_path)
    source = racine / "frontend/src/features/manga-reader/index.ts"
    assert _resoudre(source, "./styles/lecteur.css") is None


def test_aucune_arete_ne_pointe_vers_un_paquet_sans_note(tmp_path):
    """Garde-fou : chaque cle sortante doit avoir sa propre note generee."""
    paquets = scanner_frontend(_depot(tmp_path))
    for paquet in paquets.values():
        assert paquet.imports_out <= paquets.keys()
