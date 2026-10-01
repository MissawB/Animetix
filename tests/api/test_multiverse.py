"""Le lab Multiverse, pour de vrai.

Jusqu'au 2026-09-12 la synthèse rendait un gabarit fixe (« Shinji of <nom> »,
« Rei Zero »), le débitait 100 Bx, tentait de le conserver dans un Neo4j
absent et répondait « rejeté par les filtres de cohérence » ; la galerie et
le catalogue lisaient ce même Neo4j, donc toujours vides. Maintenant : le
modèle écrit l'univers (sortie structurée), la vue vérifie le solde AVANT,
conserve en base, débite APRÈS ; galerie, catalogue et PDF lisent la base.
"""

from unittest.mock import MagicMock

import pytest
from animetix.containers import get_container
from animetix.models import Profile, SyntheticUniverse, WalletTransaction
from core.domain.services.berrix_economy import FEATURE_BX_COSTS
from core.domain.services.domain_synthesizer import (
    AutonomousDomainSynthesizer,
    UniverseSchema,
    UniverseSynthesisError,
)
from django.contrib.auth.models import User
from django.urls import reverse

UNIVERSE = {
    "description": "Une cité verticale où la pluie ne s'arrête jamais.",
    "cosmology": "Le monde est une tour ; chaque étage a sa propre gravité.",
    "factions": [
        {"name": "La Guilde des Ascenseurs", "description": "Ceux qui montent."},
        {"name": "Les Sans-Étage", "description": "Ceux qui tombent."},
    ],
    "characters": [
        {
            "name": "Mizu Kaen",
            "role": "Réparatrice de câbles, sujette au vertige.",
            "power_level": 4200,
        },
        {"name": "Oro", "role": "Un ascenseur qui pense.", "power_level": 9100},
        {
            "name": "Tessa Vale",
            "role": "Archiviste du dernier étage.",
            "power_level": 3100,
        },
    ],
    "episodes": [
        {
            "number": 1,
            "title": "Rez-de-chaussée",
            "summary": "Mizu découvre que la tour a un sous-sol.",
        },
        {
            "number": 2,
            "title": "Entre deux étages",
            "summary": "Oro refuse de descendre.",
        },
    ],
}


@pytest.fixture
def user(db):
    u = User.objects.create_user(username="mv", password="x")
    profile, _ = Profile.objects.get_or_create(user=u)
    profile.wallet_balance = 500
    profile.save()
    return u


@pytest.fixture
def rich_client(api_client, user):
    api_client.force_authenticate(user=user)
    return api_client


def _universe(name="La Tour", genre="Cyberpunk", **over):
    data = {**UNIVERSE, "name": name, "genre": genre}
    data.update(over)
    return SyntheticUniverse.objects.create(**data)


# --------------------------------------------------------------------------- #
# Le synthétiseur
# --------------------------------------------------------------------------- #
def test_la_synthese_passe_par_la_sortie_structuree_et_garde_nom_et_genre():
    engine = MagicMock()
    engine.generate_structured.return_value = UniverseSchema.model_validate(UNIVERSE)
    synth = AutonomousDomainSynthesizer(inference_engine=engine)

    universe = synth.synthesize_multiverse(
        universe_name="La Tour", primary_genre="Cyberpunk"
    )

    assert universe["name"] == "La Tour" and universe["genre"] == "Cyberpunk"
    assert universe["characters"][1]["name"] == "Oro"
    assert [f["name"] for f in universe["factions"]] == [
        "La Guilde des Ascenseurs",
        "Les Sans-Étage",
    ]
    args, kwargs = engine.generate_structured.call_args
    assert args[1] is UniverseSchema
    assert "La Tour" in args[0] and "Cyberpunk" in args[0]
    # plus aucun gabarit : rien de « Shinji », « Rei Zero » ni « Disciples du Vide »
    assert "Shinji" not in str(universe) and "Rei Zero" not in str(universe)


def test_sans_moteur_ou_sans_json_valide_la_synthese_leve_au_lieu_de_rendre_un_gabarit():
    with pytest.raises(UniverseSynthesisError):
        AutonomousDomainSynthesizer(inference_engine=None).synthesize_multiverse(
            universe_name="X", primary_genre="Y"
        )
    engine = MagicMock()
    engine.generate_structured.side_effect = RuntimeError("timeout")
    with pytest.raises(UniverseSynthesisError):
        AutonomousDomainSynthesizer(inference_engine=engine).synthesize_multiverse(
            universe_name="X", primary_genre="Y"
        )


# --------------------------------------------------------------------------- #
# La vue synthesize : solde avant, base, débit après
# --------------------------------------------------------------------------- #
def _with_synthesizer(mock):
    container = get_container()
    return container.core.autonomous_domain_synthesizer.override(mock)


@pytest.mark.django_db
def test_synthese_reussie_conserve_l_univers_et_debite_apres(rich_client, user):
    synth = MagicMock()
    synth.synthesize_multiverse.return_value = {
        **UNIVERSE,
        "name": "La Tour",
        "genre": "Cyberpunk",
    }
    with _with_synthesizer(synth):
        r = rich_client.post(
            "/api/v1/singularity-lab/",
            {"action": "synthesize", "universe_name": "La Tour", "genre": "Cyberpunk"},
            format="json",
        )

    assert r.status_code == 200, r.data
    assert r.data["persisted"] is True
    assert r.data["universe"]["name"] == "La Tour"
    assert r.data["universe"]["characters"][0]["name"] == "Mizu Kaen"
    assert "evaluation" not in r.data
    saved = SyntheticUniverse.objects.get(name="La Tour")
    assert saved.creator == user and saved.genre == "Cyberpunk"
    assert r.data["universe"]["id"] == saved.id
    # Le prix suit la grille (300 Bx depuis 1dafd586), pas une constante du test.
    cout = FEATURE_BX_COSTS["multiverse_synth"]
    assert Profile.objects.get(user=user).wallet_balance == 500 - cout
    assert WalletTransaction.objects.filter(user=user, amount=-cout).count() == 1


@pytest.mark.django_db
def test_si_le_modele_ne_repond_pas_503_rien_conserve_rien_debite(rich_client, user):
    synth = MagicMock()
    synth.synthesize_multiverse.side_effect = UniverseSynthesisError("brain down")
    with _with_synthesizer(synth):
        r = rich_client.post(
            "/api/v1/singularity-lab/",
            {"action": "synthesize", "universe_name": "La Tour", "genre": "Cyberpunk"},
            format="json",
        )
    assert r.status_code == 503
    assert "Rien n'a été débité" in r.data["error"]
    assert SyntheticUniverse.objects.count() == 0
    assert Profile.objects.get(user=user).wallet_balance == 500


@pytest.mark.django_db
def test_sans_assez_de_berrix_402_avant_tout_appel_au_modele(api_client, db):
    poor = User.objects.create_user(username="poor", password="x")
    profile, _ = Profile.objects.get_or_create(user=poor)
    profile.wallet_balance = 10
    profile.save()
    api_client.force_authenticate(user=poor)
    synth = MagicMock()
    with _with_synthesizer(synth):
        r = api_client.post(
            "/api/v1/singularity-lab/",
            {"action": "synthesize", "universe_name": "La Tour", "genre": "Cyberpunk"},
            format="json",
        )
    assert r.status_code == 402
    synth.synthesize_multiverse.assert_not_called()


@pytest.mark.django_db
def test_nom_et_genre_obligatoires(rich_client):
    with _with_synthesizer(MagicMock()):
        r = rich_client.post(
            "/api/v1/singularity-lab/",
            {"action": "synthesize", "genre": "Cyberpunk"},
            format="json",
        )
    assert r.status_code == 400


# --------------------------------------------------------------------------- #
# Galerie, catalogue, PDF : lus en base
# --------------------------------------------------------------------------- #
@pytest.mark.django_db
def test_la_galerie_est_vide_sans_univers_puis_relie_chaque_univers_a_son_genre(
    api_client,
):
    r = api_client.get(reverse("api_multiverse_gallery"))
    assert r.status_code == 200 and r.json() == {"nodes": [], "links": []}

    _universe("La Tour", "Cyberpunk")
    _universe("Les Dunes", "Fantasy")
    _universe("Privé", "Fantasy", is_public=False)
    body = api_client.get(reverse("api_multiverse_gallery")).json()
    names = {n["name"] for n in body["nodes"]}
    assert names == {"Cyberpunk", "Fantasy", "La Tour", "Les Dunes"}
    tower = next(n for n in body["nodes"] if n["name"] == "La Tour")
    assert tower["type"] == "universe"
    assert tower["metadata"]["characters"] == ["Mizu Kaen", "Oro", "Tessa Vale"]
    assert {"source": "La Tour", "target": "genre_Cyberpunk"} in body["links"]


@pytest.mark.django_db
def test_le_catalogue_filtre_trie_et_pagine_en_base(api_client):
    _universe("La Tour", "Cyberpunk")
    _universe("Les Dunes", "Fantasy", characters=UNIVERSE["characters"][:1])
    _universe("Zéro", "Fantasy", description="Rien ne pousse ici.")

    body = api_client.get(reverse("api_multiverse_catalog")).json()
    assert body["pagination"] == {
        "page": 1,
        "page_size": 12,
        "total": 3,
        "total_pages": 1,
        "has_next": False,
        "has_previous": False,
    }
    assert [g["name"] for g in body["available_genres"]] == ["Fantasy", "Cyberpunk"]
    first = body["results"][0]
    assert (
        first["name"] == "Zéro" and first["genre"] == "Fantasy"
    )  # le plus récent d'abord
    assert first["factions"][0]["name"] == "La Guilde des Ascenseurs"
    assert first["episodes"][1]["title"] == "Entre deux étages"
    assert "creator_name" in first

    by_name = api_client.get(reverse("api_multiverse_catalog"), {"sort": "name"}).json()
    assert [u["name"] for u in by_name["results"]] == ["La Tour", "Les Dunes", "Zéro"]
    by_chars = api_client.get(
        reverse("api_multiverse_catalog"), {"sort": "characters"}
    ).json()
    assert by_chars["results"][-1]["name"] == "Les Dunes"
    assert by_chars["results"][-1]["character_count"] == 1

    searched = api_client.get(
        reverse("api_multiverse_catalog"), {"search": "pousse"}
    ).json()
    assert [u["name"] for u in searched["results"]] == ["Zéro"]
    genre = api_client.get(
        reverse("api_multiverse_catalog"), {"genre": "fantasy"}
    ).json()
    assert genre["pagination"]["total"] == 2

    paged = api_client.get(
        reverse("api_multiverse_catalog"),
        {"page": "2", "page_size": "999", "sort": "bogus"},
    ).json()
    assert paged["pagination"]["page_size"] == 48
    assert paged["pagination"]["has_previous"] is True and paged["results"] == []
    assert paged["filters"]["sort"] == "bogus"
    bad = api_client.get(
        reverse("api_multiverse_catalog"), {"page": "abc", "page_size": "x"}
    ).json()
    assert bad["pagination"]["page"] == 1 and bad["pagination"]["page_size"] == 12


@pytest.mark.django_db
def test_la_fiche_pdf_vient_de_la_base_et_404_sinon(api_client):
    _universe("La Tour", "Cyberpunk")
    r = api_client.get(reverse("api_multiverse_export_pdf", args=["La Tour"]))
    assert r.status_code == 200 and r["Content-Type"] == "application/pdf"
    assert b"".join(r.streaming_content).startswith(b"%PDF")
    assert "wiki_La_Tour.pdf" in r["Content-Disposition"]

    assert (
        api_client.get(
            reverse("api_multiverse_export_pdf", args=["Nulle part"])
        ).status_code
        == 404
    )

    _universe("***", "Cyberpunk")
    r = api_client.get(reverse("api_multiverse_export_pdf", args=["***"]))
    assert "wiki_multiverse_lore.pdf" in r["Content-Disposition"]


def test_universe_schema_accepts_the_french_keys_the_model_actually_returns():
    """Prod, 2026-09-19 : consigne en français, JSON valide aux clés `nom`,
    `titre`, `numero`, `résumé` — sept erreurs de validation pour un univers
    bien formé, 503 « rien débité » après 133 s de génération."""
    from core.domain.services.domain_synthesizer import UniverseSchema

    u = UniverseSchema.model_validate(
        {
            "description": "Une tour sans fin.",
            "cosmologie": "La pluie ne s'arrête jamais.",
            "factions": [{"nom": "Les Hydraulistes", "description": "Ils règnent."}],
            "personnages": [
                {"nom": "Ael", "rôle": "Gardienne"},
                {"nom": "Brom", "rôle": "Ingénieur", "niveau": 4200},
            ],
            "épisodes": [
                {"numéro": 1, "titre": "La Tour de Pluie", "résumé": "Tout commence."}
            ],
        }
    )
    assert u.cosmology.startswith("La pluie")
    assert [c.name for c in u.characters] == ["Ael", "Brom"]
    assert u.characters[1].power_level == 4200
    assert u.episodes[0].title == "La Tour de Pluie"
    assert (
        u.model_dump()["episodes"][0]["summary"] == "Tout commence."
    )  # clés anglaises en sortie
