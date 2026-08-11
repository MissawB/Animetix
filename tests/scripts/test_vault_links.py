from pathlib import Path

from scripts.vault.check_links import verifier

RACINE_DEPOT = Path(__file__).resolve().parents[2]


def _vault(tmp_path: Path, contenu_note: str) -> Path:
    (tmp_path / "vault" / "domaines").mkdir(parents=True)
    (tmp_path / "vault" / "carte").mkdir(parents=True)
    (tmp_path / "docs").mkdir(parents=True)
    (tmp_path / "vault" / "carte" / "backend-core-domain.md").write_text(
        "# carte\n", encoding="utf-8", newline="\n"
    )
    (tmp_path / "docs" / "ARCHITECTURE.md").write_text(
        "# archi\n", encoding="utf-8", newline="\n"
    )
    (tmp_path / "vault" / "domaines" / "inference.md").write_text(
        contenu_note, encoding="utf-8", newline="\n"
    )
    return tmp_path


def test_un_vault_sain_ne_remonte_rien(tmp_path):
    racine = _vault(
        tmp_path,
        "Voir [[backend-core-domain]] et [ARCHITECTURE](../../docs/ARCHITECTURE.md).\n",
    )
    assert verifier(racine) == []


def test_un_wikilien_mort_est_signale(tmp_path):
    racine = _vault(tmp_path, "Voir [[backend-paquet-inexistant]].\n")
    casses = verifier(racine)
    assert len(casses) == 1
    assert "backend-paquet-inexistant" in casses[0]


def test_un_lien_relatif_mort_est_signale(tmp_path):
    racine = _vault(tmp_path, "Voir [spec](../../docs/PAS_LA.md).\n")
    casses = verifier(racine)
    assert len(casses) == 1
    assert "PAS_LA.md" in casses[0]


def test_un_lien_vers_ops_est_tolere(tmp_path):
    racine = _vault(tmp_path, "Voir [[ops/incidents-facturation]].\n")
    assert verifier(racine) == []


def test_une_ancre_ne_casse_pas_la_resolution(tmp_path):
    racine = _vault(
        tmp_path,
        "Voir [[backend-core-domain#Fichiers]] et [archi](../../docs/ARCHITECTURE.md#couches).\n",
    )
    assert verifier(racine) == []


def test_un_alias_de_wikilien_est_ignore(tmp_path):
    racine = _vault(tmp_path, "Voir [[backend-core-domain|le domaine]].\n")
    assert verifier(racine) == []


def test_une_url_externe_est_ignoree(tmp_path):
    racine = _vault(tmp_path, "Voir [prod](https://animetix.xyz).\n")
    assert verifier(racine) == []


def test_un_wikilien_ambigu_est_signale(tmp_path):
    racine = _vault(tmp_path, "Voir [[NOTES]].\n")
    (tmp_path / "docs" / "NOTES.md").write_text("# a\n", encoding="utf-8", newline="\n")
    (tmp_path / "vault" / "carte" / "NOTES.md").write_text(
        "# b\n", encoding="utf-8", newline="\n"
    )
    casses = verifier(racine)
    assert len(casses) == 1
    assert "ambigu" in casses[0]


def test_un_nom_unique_reste_accepte(tmp_path):
    racine = _vault(tmp_path, "Voir [[backend-core-domain]].\n")
    assert verifier(racine) == []


def test_le_vault_reel_na_aucun_lien_casse():
    assert verifier(RACINE_DEPOT) == []
