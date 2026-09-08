"""`deploy_jobs.py --only <job>` : un seul job, jamais tout le manifeste.

Toute la journee du 2026-09-07 a tenu a une regle : ne JAMAIS relancer
`deploy_jobs.py` en bloc. La prod a derive du manifeste (trois schedulers en
pause volontairement, un job retire), et le script reapplique tout -- il
reveillerait les triggers en pause et leurs reveils de L4. Chaque reparation
s'est donc faite en `gcloud run jobs update` cible, a la main, en recopiant
22 variables.

Mais CREER un job nouveau (animetix-build-text-index) demande ses 22
variables, ses 15 secrets, son reseau : exactement ce que le script sait
faire, et qu'on ne peut pas lui demander sans qu'il touche aux 8 autres.
D'ou `--only` : la meme logique, restreinte a un nom.
"""

import pytest

from scripts.deploy.gcp import deploy_jobs

ITEMS = [
    {"name": "animetix-sync-catalog", "args": "x", "schedule": "0 2 * * *"},
    {"name": "animetix-build-text-index", "args": "y", "schedule": ""},
]


def test_without_only_every_job_is_selected():
    assert deploy_jobs.select_jobs(ITEMS, only=None) == ITEMS


def test_only_restricts_to_the_named_job():
    assert deploy_jobs.select_jobs(ITEMS, only="animetix-build-text-index") == [
        ITEMS[1]
    ]


def test_an_unknown_name_fails_instead_of_deploying_nothing_quietly():
    """Zero job selectionne « avec succes », c'est une faute de frappe qui
    passe pour un deploiement. Le script doit nommer ce qu'il connait."""
    with pytest.raises(SystemExit):
        deploy_jobs.select_jobs(ITEMS, only="animetix-build-txt-index")


def test_main_exposes_the_flag():
    import pathlib

    source = pathlib.Path(deploy_jobs.__file__).read_text(encoding="utf-8")
    assert '"--only"' in source
    assert (
        "select_jobs(" in source
    ), "le drapeau doit passer par select_jobs, pas par un filtre ad hoc"
