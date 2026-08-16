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
    # Sens 1 : pas de copie orpheline, qui ne s'afficherait nulle part.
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
