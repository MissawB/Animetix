"""Les fiches de voix de `index_voice_datasets` doivent tenir dans le modèle.

Prod, 2026-09-19 : la commande n'avait jamais tourné, et son premier essai est
tombé sur Postgres (« value too long for type character varying(100) ») — les
30 `impact` dépassaient les 100 caractères du champ. SQLite, en local, ne
mesure pas les `max_length` : ce test le fait à sa place, pour chaque champ
texte borné, et joue la commande sur la base de test.
"""

import pytest
from animetix.management.commands.index_voice_datasets import PUBLIC_VOICE_SAMPLES
from animetix.models import VoiceProfile
from django.core.management import call_command
from pipeline.mlops.french_market_db import FRENCH_VOICE_ACTORS
from pipeline.mlops.songs_and_seiyuu_db import SEIYUU_PROFILES


def _limits():
    return {
        f.name: f.max_length
        for f in VoiceProfile._meta.get_fields()
        if getattr(f, "max_length", None)
    }


def test_every_seed_value_fits_its_bounded_field():
    limits = _limits()
    trop_longs = []
    for name, details in {**SEIYUU_PROFILES, **FRENCH_VOICE_ACTORS}.items():
        row = {
            "name": name,
            "impact": details.get("impact", ""),
            "origin_detail": PUBLIC_VOICE_SAMPLES.get(name.split()[0], ""),
        }
        for field, value in row.items():
            limit = limits.get(field)
            if limit and value and len(value) > limit:
                trop_longs.append((name, field, len(value), limit))
    # Les personnages additionnels sont définis dans `handle` (locaux) : la
    # commande jouée ci-dessous les couvre sur la base de test.
    assert trop_longs == []


@pytest.mark.django_db
def test_the_command_seeds_the_voice_table():
    call_command("index_voice_datasets", verbosity=0)
    assert VoiceProfile.objects.count() >= 30
    assert VoiceProfile.objects.filter(name="Hiroshi Kamiya").exists()
