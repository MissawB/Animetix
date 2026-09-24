"""`translate_synopses` : l'étape D de la spec « fiches enrichies ».

0 / 2 184 anime avaient un `synopsis_fr` en prod (2026-09-24) : chaque fiche
/fr/ portait un texte anglais. Traduits une fois par le 27B et stockés ;
jamais à la volée (décision passée sur la traduction Gemini de la fiche).
"""

from unittest.mock import MagicMock, patch

import pytest
from animetix.models import MediaItem
from django.core.management import call_command

CMD = "animetix.management.commands.translate_synopses"
EN = " ".join(["The pilot fights the angels and his own solitude."] * 8)
FR = " ".join(
    ["Le pilote combat les anges et sa propre solitude, et le monde le regarde."] * 7
)


def _llm(*answers):
    llm = MagicMock()
    llm.generate.side_effect = list(answers)
    return llm


def _run(llm, **opts):
    with patch(f"{CMD}._llm_service", return_value=llm):
        call_command("translate_synopses", **opts)


def _work(ext="30", pop=100, **kw):
    fields = dict(media_type="Anime", title=f"W{ext}", synopsis_en=EN, popularity=pop)
    fields.update(kw)
    return MediaItem.objects.create(external_id=ext, **fields)


@pytest.mark.django_db
def test_a_valid_translation_is_stored_in_synopsis_fr():
    _work()
    _run(_llm(FR))
    assert MediaItem.objects.get(external_id="30").synopsis_fr == FR


@pytest.mark.django_db
def test_the_most_popular_works_go_first_and_limit_is_respected():
    _work("1", pop=10)
    _work("2", pop=90)
    llm = _llm(FR)
    _run(llm, limit=1)
    assert MediaItem.objects.get(external_id="2").synopsis_fr == FR
    assert not MediaItem.objects.get(external_id="1").synopsis_fr


@pytest.mark.django_db
def test_a_work_already_translated_is_never_retranslated():
    _work(synopsis_fr="Déjà traduit.")
    llm = _llm()
    _run(llm)
    llm.generate.assert_not_called()


@pytest.mark.django_db
def test_a_short_english_synopsis_is_not_worth_translating():
    _work(synopsis_en="Short.")
    llm = _llm()
    _run(llm)
    llm.generate.assert_not_called()


@pytest.mark.django_db
def test_the_thought_block_and_a_preamble_are_stripped():
    _work()
    _run(_llm(f"<thought>je traduis</thought>Voici la traduction :\n\n{FR}"))
    assert MediaItem.objects.get(external_id="30").synopsis_fr == FR


@pytest.mark.django_db
@pytest.mark.parametrize(
    "bad",
    [
        EN,  # rendu en anglais
        "Trop court.",  # tronqué
        "",  # vide
    ],
)
def test_an_implausible_translation_is_rejected_and_nothing_is_written(bad):
    _work()
    _run(_llm(bad))
    assert not MediaItem.objects.get(external_id="30").synopsis_fr


@pytest.mark.django_db
def test_an_engine_failure_on_one_work_does_not_stop_the_others():
    from core.domain.exceptions import InferenceError

    _work("1", pop=90)
    _work("2", pop=10)
    _run(_llm(InferenceError("brain 503"), FR))
    assert not MediaItem.objects.get(external_id="1").synopsis_fr
    assert MediaItem.objects.get(external_id="2").synopsis_fr == FR


@pytest.mark.django_db
def test_dry_run_writes_nothing():
    _work()
    _run(_llm(FR), dry_run=True)
    assert not MediaItem.objects.get(external_id="30").synopsis_fr
