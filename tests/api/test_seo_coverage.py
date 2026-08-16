import json
import pathlib

import pytest
from animetix.seo.resolver import resolve
from animetix.seo.table import load_table
from animetix.sitemaps import STATIC_PATHS

FIXTURE = (
    pathlib.Path(__file__).resolve().parents[1] / "fixtures" / "seo_expectations.json"
)
CASES = json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"]


@pytest.mark.parametrize("lang", ["fr", "en"])
def test_every_seo_key_is_a_declared_static_path(lang):
    # Sens 1 seulement : pas de copie orpheline, qui ne s'afficherait nulle
    # part. Le sens inverse (« tout STATIC_PATHS a une clé ») n'est
    # volontairement PAS vérifié ici : le repli composé couvre par
    # construction les 45 pages du palier 2, et exiger l'inverse rendrait ce
    # test rouge dès son introduction — ça ne retiendrait donc aucune
    # régression. Même arbitrage que NAMESPACES dans
    # translationCompleteness.test.ts.
    keys = {key for key in load_table(lang) if not key.startswith("_")}
    assert keys - set(STATIC_PATHS) == set()


@pytest.mark.parametrize("lang", ["fr", "en"])
def test_the_fallback_sections_are_declared_in_both_languages(lang):
    assert load_table(lang).get("_fallback", {}).get("default")


def test_the_two_languages_declare_exactly_the_same_keys():
    assert set(load_table("fr")) == set(load_table("en"))


@pytest.mark.parametrize("case", CASES, ids=[c["path"] for c in CASES])
def test_the_shared_fixture_matches_the_python_resolver(case):
    meta = resolve(f"/{case['lang']}{case['path']}", case["lang"])
    for field in ("title", "robots", "canonical"):
        if field in case:
            assert getattr(meta, field) == case[field], field
    # La prose du repli n'est pas épinglée (elle évoluerait sans arrêt) :
    # seule la SECTION choisie l'est, contre le texte réel de la table.
    if "fallback_section" in case:
        fallbacks = load_table(case["lang"]).get("_fallback", {})
        assert meta.description == fallbacks[case["fallback_section"]], "description"
