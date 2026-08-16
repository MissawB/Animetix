import pytest
from animetix.seo.table import load_table

TIER_ONE = [
    "/",
    "/about/",
    "/contact/",
    "/privacy/",
    "/pricing/",
    "/sponsors/",
    "/support/",
    "/explore/",
    "/explore/market/",
    "/explore/seichijunrei/",
    "/search/",
    "/graph/",
    "/graph/map/",
    "/multiverse/catalog/",
    "/games/hub/",
    "/akinetix/",
    "/quiz-who/",
    "/blindtest/",
    "/covertest/",
    "/undercover/",
    "/codemanga/",
    "/emoji/",
    "/daily-challenge/",
    "/clubs/",
    "/leaderboard/",
    "/achievements/",
    "/social/transparency/",
    "/social/open-data/",
    "/lab/",
    "/research/papers/",
    "/guide/archetypes/",
    "/developer/",
]


@pytest.mark.parametrize("lang", ["fr", "en"])
@pytest.mark.parametrize("path", TIER_ONE)
def test_every_tier_one_page_has_written_copy(lang, path):
    entry = load_table(lang).get(path)
    assert entry, f"{path} ({lang}) n'a pas de copie écrite"
    assert entry["title"] and entry["description"]


@pytest.mark.parametrize("lang", ["fr", "en"])
@pytest.mark.parametrize("path", TIER_ONE)
def test_the_copy_respects_the_length_budget(lang, path):
    entry = load_table(lang)[path]
    assert len(entry["title"]) <= 60, entry["title"]
    assert 120 <= len(entry["description"]) <= 155, entry["description"]


@pytest.mark.parametrize("lang", ["fr", "en"])
def test_no_two_pages_share_a_title_or_a_description(lang):
    table = load_table(lang)
    titles = [table[p]["title"] for p in TIER_ONE]
    descriptions = [table[p]["description"] for p in TIER_ONE]
    assert len(set(titles)) == len(titles)
    assert len(set(descriptions)) == len(descriptions)
