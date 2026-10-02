"""Le sens des difficultés du mode classique et d'Undercover (une catégorie).

Constaté le 2026-10-02 : `DIFFICULTY_SETTINGS` était INVERSÉ par rapport au
lobby. Le lobby promet « Facile : titres très connus » et « Impossible :
pépites obscures » ; le serveur tirait en Facile parmi les 1 000 animes les
plus populaires et en Impossible parmi les 50 plus connus. Le catalogue est
trié par popularité décroissante : un plafond plus BAS = des œuvres plus
connues = plus facile.
"""

import pytest
from animetix.services import AKINETIX_DIFFICULTY_RANK, DIFFICULTY_SETTINGS

ORDER = ["Easy", "Normal", "Hard", "Impossible"]


@pytest.mark.parametrize("universe", sorted(DIFFICULTY_SETTINGS))
def test_the_pool_grows_from_easy_to_impossible(universe):
    pools = [DIFFICULTY_SETTINGS[universe][level] for level in ORDER]
    assert pools == sorted(pools) and len(set(pools)) == len(pools), pools


@pytest.mark.parametrize("universe", sorted(DIFFICULTY_SETTINGS))
def test_easy_only_draws_very_famous_works(universe):
    # « Titres très connus » : pas plus large que le Facile d'Akinetix.
    assert DIFFICULTY_SETTINGS[universe]["Easy"] <= AKINETIX_DIFFICULTY_RANK["Easy"]


def test_the_classic_lobby_says_the_pool_size():
    """Le sous-titre du lobby annonce le bassin réel (« Top 100 »…)."""
    import json
    import pathlib

    root = pathlib.Path(__file__).resolve().parents[3]
    for lang in ("fr", "en"):
        locale = json.loads(
            (root / f"frontend/public/locales/{lang}/translation.json").read_text(
                encoding="utf-8"
            )
        )
        subs = locale["games"]["classic"]["lobby"]["difficulties"]
        for level in ORDER:
            text = subs[level.lower()]["sub"]
            assert "{{count}}" in text, (lang, level, text)


def test_the_lobby_pools_match_the_server_table():
    import pathlib
    import re

    ts = (
        pathlib.Path(__file__).resolve().parents[3]
        / "frontend/src/pages/games/classicPools.ts"
    ).read_text(encoding="utf-8")
    front = {
        universe: dict(re.findall(r"(\w+): (\d+)", body))
        for universe, body in re.findall(r"(\w+): \{([^}]*)\}", ts)
    }
    assert {
        u: {k: int(v) for k, v in levels.items()} for u, levels in front.items()
    } == (DIFFICULTY_SETTINGS)
