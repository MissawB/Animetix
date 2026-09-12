"""Les fiches de personnes disent ce que la base sait, et rien d'autre.

`/character/:id/` et `/staff/:id/` affichaient des valeurs inventées
(« Archétype : Analytique », « Source certifiée Nexus ») parce que l'API ne
servait que nom, portrait, biographie et favoris. Désormais un personnage
reçoit ses œuvres résolues depuis `metadata.origin`, un acteur ses titres
TMDB tels quels, et le pré-rendu serveur suit."""

import pytest
from animetix.models import MediaItem
from animetix.people import appears_in, known_for
from animetix.seo.media import resolve_media
from django.urls import reverse


@pytest.fixture(autouse=True)
def _clear_seo_cache():
    from django.core.cache import cache

    cache.clear()
    yield
    cache.clear()


def _work(external_id, media_type, title, year=None):
    return MediaItem.objects.create(
        external_id=external_id,
        media_type=media_type,
        title=title,
        release_year=year,
        image_url=f"https://img.example/{external_id}.jpg",
    )


def _character(external_id="422", name="Guts", origin="Kenpuu Denki Berserk"):
    return MediaItem.objects.create(
        external_id=external_id,
        media_type="Character",
        title=name,
        description="Guts is the protagonist of Berserk.",
        popularity=23218,
        image_url="https://img.example/guts.png",
        metadata={"origin": origin},
    )


def _actor(
    external_id="18897", name="Jackie Chan", known=("Rush Hour", "Police Story")
):
    return MediaItem.objects.create(
        external_id=external_id,
        media_type="Actor",
        title=name,
        description="Hong Kong actor.",
        image_url="https://img.example/chan.jpg",
        metadata={"gender": "Male", "known_for": list(known)},
    )


@pytest.mark.django_db
def test_les_oeuvres_d_un_personnage_viennent_de_origin_suffixe_d_annee_compris():
    _work("33", "Anime", "Kenpuu Denki Berserk", 1997)
    _work("34", "Anime", "Kenpuu Denki Berserk (2016)", 2016)
    _work("22", "Manga", "Kenpuu Denki Berserk", 1989)
    _work("99", "Anime", "Kenpuu Denki Berserk Remix")  # pas un suffixe d'année
    _work("1", "Anime", "One Piece")

    works = appears_in(_character())

    assert [(w["media_type"], w["id"]) for w in works] == [
        ("Anime", "33"),
        ("Anime", "34"),
        ("Manga", "22"),
    ]
    assert works[0]["title"] == "Kenpuu Denki Berserk"
    assert works[0]["image"] == "https://img.example/33.jpg"


@pytest.mark.django_db
def test_sans_origin_ou_sans_oeuvre_dans_le_catalogue_la_liste_est_vide():
    assert appears_in(_character(origin="")) == []
    assert appears_in(_character(external_id="2", origin="Inconnu")) == []


@pytest.mark.django_db
def test_les_titres_d_un_acteur_sont_servis_tels_quels():
    assert known_for(_actor()) == ["Rush Hour", "Police Story"]


@pytest.mark.django_db
def test_le_detail_d_un_personnage_porte_ses_oeuvres_et_celui_d_une_oeuvre_non(
    api_client,
):
    _work("33", "Anime", "Kenpuu Denki Berserk", 1997)
    _character()

    r = api_client.get(
        reverse(
            "api_media_detail", kwargs={"media_type": "Character", "item_id": "422"}
        )
    )
    assert r.status_code == 200
    assert r.data["title"] == "Guts"
    assert [w["id"] for w in r.data["appears_in"]] == ["33"]
    assert "known_for" not in r.data

    r = api_client.get(
        reverse("api_media_detail", kwargs={"media_type": "Anime", "item_id": "33"})
    )
    assert "appears_in" not in r.data and "known_for" not in r.data


@pytest.mark.django_db
def test_le_detail_d_un_acteur_porte_ses_titres(api_client):
    _actor()
    r = api_client.get(
        reverse("api_media_detail", kwargs={"media_type": "Actor", "item_id": "18897"})
    )
    assert r.data["known_for"] == ["Rush Hour", "Police Story"]
    assert "appears_in" not in r.data


@pytest.mark.django_db
def test_la_route_character_est_pre_rendue_comme_une_fiche_de_personnage():
    _work("33", "Anime", "Kenpuu Denki Berserk", 1997)
    _character()

    meta = resolve_media("/character/422/", "fr")

    assert meta.title == "Guts — Animetix"
    assert meta.canonical == "https://animetix.xyz/fr/character/422/"
    assert meta.alternates["en"] == "https://animetix.xyz/en/character/422/"
    assert [s["heading"] for s in meta.sections] == ["Portrait", "Apparaît dans"]
    assert meta.sections[1]["items"] == ["Kenpuu Denki Berserk"]
    # Un personnage n'est ni une œuvre ni une personne : fil d'Ariane seul.
    assert [b["@type"] for b in meta.jsonld] == ["BreadcrumbList"]
    assert meta.jsonld[0]["itemListElement"][1]["name"] == "Personnage"


@pytest.mark.django_db
def test_media_character_reste_servi_mais_son_canonical_pointe_vers_character():
    _character()
    meta = resolve_media("/media/Character/422/", "fr")
    assert meta.canonical == "https://animetix.xyz/fr/character/422/"


@pytest.mark.django_db
def test_la_route_staff_est_pre_rendue_comme_un_acteur_avec_un_schema_person():
    _actor()

    meta = resolve_media("/staff/18897/", "en")

    assert meta.title == "Jackie Chan — Animetix"
    assert meta.canonical == "https://animetix.xyz/en/staff/18897/"
    assert [s["heading"] for s in meta.sections] == ["Portrait", "Known for"]
    assert meta.sections[1]["items"] == ["Rush Hour", "Police Story"]
    assert [b["@type"] for b in meta.jsonld] == ["Person", "BreadcrumbList"]
    assert meta.jsonld[1]["itemListElement"][1]["name"] == "Actor"


@pytest.mark.django_db
def test_une_personne_inconnue_rend_none_et_une_oeuvre_garde_son_pre_rendu():
    assert resolve_media("/character/999999/", "fr") is None
    _work("21", "Anime", "One Piece", 1999)
    meta = resolve_media("/media/Anime/21/", "fr")
    assert meta.canonical == "https://animetix.xyz/fr/media/Anime/21/"
    assert "TVSeries" in [b["@type"] for b in meta.jsonld]
