from pathlib import Path

from scripts.vault.generate_map import generer


def _depot(tmp_path: Path) -> Path:
    fichiers = {
        "backend/core/domain/game.py": "import os\n",
        "frontend/src/hooks/useBx.ts": "export const useBx = () => 0;\n",
        "backend/api/animetix/containers/__init__.py": "",
    }
    for chemin, contenu in fichiers.items():
        cible = tmp_path / chemin
        cible.parent.mkdir(parents=True, exist_ok=True)
        cible.write_text(contenu, encoding="utf-8", newline="\n")
    return tmp_path


def test_une_note_par_paquet_plus_index_et_cablage(tmp_path):
    racine = _depot(tmp_path)
    sortie = racine / "vault" / "carte"
    generer(racine, sortie)
    noms = {chemin.name for chemin in sortie.glob("*.md")}
    assert "backend-core-domain.md" in noms
    assert "frontend-src-hooks.md" in noms
    assert "index.md" in noms
    assert "cablage-di.md" in noms


def test_la_generation_est_deterministe(tmp_path):
    racine = _depot(tmp_path)
    sortie = racine / "vault" / "carte"
    generer(racine, sortie)
    premier = {c.name: c.read_bytes() for c in sorted(sortie.glob("*.md"))}
    generer(racine, sortie)
    second = {c.name: c.read_bytes() for c in sorted(sortie.glob("*.md"))}
    assert premier == second


def test_une_note_orpheline_est_supprimee(tmp_path):
    racine = _depot(tmp_path)
    sortie = racine / "vault" / "carte"
    generer(racine, sortie)
    orpheline = sortie / "backend-paquet-disparu.md"
    orpheline.write_text(
        "reste d'une generation precedente\n", encoding="utf-8", newline="\n"
    )
    generer(racine, sortie)
    assert not orpheline.exists()


def test_les_fins_de_ligne_sont_en_lf(tmp_path):
    racine = _depot(tmp_path)
    sortie = racine / "vault" / "carte"
    generer(racine, sortie)
    assert b"\r\n" not in (sortie / "index.md").read_bytes()
