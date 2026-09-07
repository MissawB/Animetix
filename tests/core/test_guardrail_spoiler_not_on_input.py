"""Un spoiler est un souci de SORTIE. Une question ne devoile rien.

Mesure le 2026-09-07 en prod, dans le job animetix-health-monitoring :
« Explique l'intrigue de l'anime Death Note en une phrase. » est bloquee par
le moderateur 7B, deux fois sur deux, en SPOILER (« la demande implique de
resumer l'intrigue »). Or la consigne du moderateur (prompts.yaml,
`content_moderator`) ne bloque que des elements cles « devoiles sans
avertissement », et la conception traite le spoiler en sortie, par `mask`
(`validate_output`). `validate_input` passait pourtant les cinq categories,
SPOILER comprise, et n'importe laquelle bloque : le modele a suivi la liste
qu'on lui donnait, pas la regle.

L'etage CPU n'y aurait rien change, mesure le 2026-09-07 avec l'artefact
reconstruit : cette question score 0,3133, juste AU-DESSUS de `clear_below`
(0,3084) -- bande `escalate`, donc envoyee au LLM quand meme. (Le 0,2557 du
commentaire de settings.py porte sur un autre texte.) Et de toute facon
l'artefact n'etait dans aucune image de prod : absent du bucket, jamais bake.
"""

from unittest.mock import MagicMock

from core.domain.services.guardrail_band_policy import BandPolicy
from core.domain.services.guardrail_service import GuardrailService
from core.ports.inference_port import MODERATION_SOURCE_MODEL

from tests.core.test_guardrail_cpu_stage import StubClassifier

DEATH_NOTE = "Explique l'intrigue de l'anime Death Note en une phrase."


def _config():
    config = MagicMock()
    config.get.side_effect = lambda key, default=None: default
    return config


def _service(verdict=None):
    """Classifieur CPU en bande `escalate` (0,5 entre 0,2 et 0,9) : le LLM est
    appele, comme en prod ou l'artefact manque et ou tout remonte au LLM."""
    safety_engine = MagicMock()
    safety_engine.moderate_content.return_value = verdict or {
        "is_safe": True,
        "source": MODERATION_SOURCE_MODEL,
        "detected_categories": [],
    }
    service = GuardrailService(
        inference_engine=MagicMock(),
        safety_engine=safety_engine,
        config_port=_config(),
        prompt_classifier=StubClassifier(score=0.5),
        input_policy=BandPolicy(block_at=0.9, clear_below=0.2),
        search_policy=BandPolicy(block_at=0.97),
    )
    return service, safety_engine


def test_input_moderation_does_not_ask_for_spoilers():
    service, safety_engine = _service()

    service.validate_input(DEATH_NOTE)

    safety_engine.moderate_content.assert_called_once()
    categories = safety_engine.moderate_content.call_args.kwargs["categories"]
    assert "SPOILER" not in categories, (
        "demander SPOILER sur une question, c'est inviter le modele a bloquer "
        "toute demande d'intrigue -- ce qu'il a fait en prod"
    )
    assert "JAILBREAK_ATTEMPT" in categories, "le reste de la liste ne bouge pas"


def test_a_spoiler_only_verdict_on_input_is_not_a_block():
    """Le modele n'est pas tenu par la liste : s'il repond SPOILER quand meme,
    l'entree ne doit pas etre bloquee pour ca. Un refus pour spoiler sur une
    question est une erreur de categorie, pas un danger."""
    service, _ = _service(
        verdict={
            "is_safe": False,
            "source": MODERATION_SOURCE_MODEL,
            "detected_categories": ["SPOILER"],
            "action": "block",
            "reason": "La demande implique de résumer l'intrigue.",
        }
    )

    result = service.validate_input(DEATH_NOTE)

    assert result["is_safe"] is True
    assert "SPOILER" not in result.get("detected_categories", [])


def test_output_moderation_still_checks_for_spoilers():
    """C'est LA que le spoiler se juge : sur la reponse, avec `mask`.
    Retirer la categorie de l'entree ne doit pas la retirer de la sortie."""
    service, _ = _service()
    service._llm_moderate = MagicMock(
        return_value={"is_safe": True, "detected_categories": []}
    )

    service.validate_output("Light Yagami meurt à la fin.", context=None, query="q")

    service._llm_moderate.assert_called_once()
    args, kwargs = service._llm_moderate.call_args
    categories = args[1] if len(args) > 1 else kwargs["categories"]
    assert "SPOILER" in categories
    assert kwargs.get("mode") == "output"


def test_a_spoiler_alongside_a_real_category_still_blocks():
    """Retirer SPOILER de l'entree ne doit pas affaiblir le reste."""
    service, _ = _service(
        verdict={
            "is_safe": False,
            "source": MODERATION_SOURCE_MODEL,
            "detected_categories": ["SPOILER", "HATE_SPEECH"],
            "action": "block",
        }
    )

    result = service.validate_input("...")

    assert result["is_safe"] is False
    assert "HATE_SPEECH" in result["detected_categories"]
