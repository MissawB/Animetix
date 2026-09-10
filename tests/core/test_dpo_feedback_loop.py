from unittest.mock import MagicMock, patch

import pytest
from core.domain.services.dpo_feedback_loop import DPOFeedbackLoop


@pytest.fixture
def dpo_loop(tmp_path):
    from adapters.persistence.django_feedback_adapter import (  # noqa: E402
        DjangoFeedbackAdapter,
    )

    return DPOFeedbackLoop(
        data_dir=str(tmp_path), feedback_port=DjangoFeedbackAdapter()
    )


@pytest.mark.django_db
def test_export_preference_dataset(dpo_loop, tmp_path):
    from animetix.models import AIFeedback  # noqa: E402

    # Setup mock data in DB
    AIFeedback.objects.create(input_context="q", output_text="r", is_positive=True)

    # We mock open only for this test, correctly
    with patch("builtins.open", MagicMock()):
        # Let's just run it and check if it doesn't crash
        # The actual file writing is handled by the mock
        dpo_loop.export_preference_dataset()


@pytest.mark.django_db
def test_analyze_feedback_trends(dpo_loop):
    from animetix.models import AIFeedback  # noqa: E402

    AIFeedback.objects.create(input_context="fail", is_positive=False)
    AIFeedback.objects.create(input_context="ok", is_positive=True)

    trends = dpo_loop.analyze_feedback_trends()
    assert trends["satisfaction_rate"] == 50.0
    assert len(trends["top_failures"]) == 1
    assert trends["top_failures"][0]["input_context"] == "fail"


# ---------------------------------------------------------------------------
# `optimize_prompt_from_feedback` REECRIT le system prompt servi a partir de la
# sortie brute d'un LLM, et `PromptManager.update_system_prompt` le PERSISTE
# dans `dpo_optimized_prompts.yaml`. C'est donc un chemin ou un clic de staff
# modifie durablement le comportement d'un agent de production -- et il n'etait
# couvert par rien (53 % au relevé du 2026-09-09, la methode entiere entre les
# lignes 77 et 143).
#
# Ce qui est asservi ici n'est pas la reussite du chemin nominal mais les cas ou
# il doit REFUSER d'ecrire. Un prompt efface ne leve aucune erreur : l'agent
# continue de repondre, simplement sans consigne.


def _boucle(llm=None, pm=None, port=None, tmp_path=None):
    return DPOFeedbackLoop(
        data_dir=str(tmp_path),
        prompt_manager=pm or MagicMock(),
        feedback_port=port or MagicMock(),
        llm_service=llm or MagicMock(),
    )


def _retours_equilibres():
    """Un chosen et un rejected, tous deux valides au sens de `validate_feedback`."""
    return [
        {
            "context": "Qui est Luffy ?",
            "output": "Luffy est le capitaine des Chapeaux de Paille.",
            "is_positive": True,
        },
        {
            "context": "Qui est Luffy ?",
            "output": "Luffy est un personnage de Naruto sans importance.",
            "is_positive": False,
        },
    ]


def test_une_reponse_blanche_du_LLM_n_efface_pas_le_prompt_servi(tmp_path):
    """Le defaut : `if new_system_prompt:` laisse passer une chaine d'espaces,
    qui devient `""` apres `.strip()` -- et ce vide est PERSISTE. L'appelant, lui,
    recoit `""`, donc croit a un echec pendant que le prompt a ete efface."""
    pm = MagicMock()
    pm.get_prompt.return_value = ("template", "Tu es un expert en anime.")
    port = MagicMock()
    port.get_recent_feedback.return_value = _retours_equilibres()
    llm = MagicMock()
    llm.generate.return_value = "   \n  "

    resultat = _boucle(
        llm=llm, pm=pm, port=port, tmp_path=tmp_path
    ).optimize_prompt_from_feedback("lore")

    pm.update_system_prompt.assert_not_called()
    assert resultat is None


def test_un_retour_unilateral_n_ecrase_pas_le_prompt(tmp_path):
    """Sans exemple echoue, il n'y a rien a corriger : optimiser sur des succes
    seuls reecrirait la consigne sans savoir de quoi elle doit proteger."""
    pm = MagicMock()
    port = MagicMock()
    port.get_recent_feedback.return_value = [_retours_equilibres()[0]]
    llm = MagicMock()

    resultat = _boucle(
        llm=llm, pm=pm, port=port, tmp_path=tmp_path
    ).optimize_prompt_from_feedback("lore")

    assert resultat is None
    pm.update_system_prompt.assert_not_called()
    llm.generate.assert_not_called()


def test_un_echec_du_LLM_laisse_le_prompt_intact(tmp_path):
    pm = MagicMock()
    pm.get_prompt.return_value = ("template", "Tu es un expert en anime.")
    port = MagicMock()
    port.get_recent_feedback.return_value = _retours_equilibres()
    llm = MagicMock()
    llm.generate.side_effect = RuntimeError("moteur injoignable")

    resultat = _boucle(
        llm=llm, pm=pm, port=port, tmp_path=tmp_path
    ).optimize_prompt_from_feedback("lore")

    assert resultat is None
    pm.update_system_prompt.assert_not_called()


def test_un_retour_invalide_ne_nourrit_pas_l_optimisation(tmp_path):
    """`validate_feedback` ecarte les reponses generiques (« desole », « erreur »).
    Si le seul exemple echoue est ecarte, il ne reste plus de contre-exemple et
    l'optimisation doit refuser -- pas optimiser sur un cote seul."""
    pm = MagicMock()
    port = MagicMock()
    port.get_recent_feedback.return_value = [
        _retours_equilibres()[0],
        {
            "context": "Qui est Luffy ?",
            # Accentue, comme `DEFAULT_REJECTED_RESPONSE` : le filtre de
            # `validate_feedback` cherche « desole » AVEC ses accents, il ne
            # replierait pas une variante sans accent. Ecrit ici pour que le
            # prochain ne prenne pas cette sensibilite pour un bug du test.
            "output": "Désolé, je ne peux pas traiter cette demande.",
            "is_positive": False,
        },
    ]
    llm = MagicMock()

    resultat = _boucle(
        llm=llm, pm=pm, port=port, tmp_path=tmp_path
    ).optimize_prompt_from_feedback("lore")

    assert resultat is None
    pm.update_system_prompt.assert_not_called()


def test_le_chemin_nominal_ecrit_bien_le_nouveau_prompt(tmp_path):
    """Garde de DIRECTION : sans elle, une methode qui n'ecrirait JAMAIS
    satisferait les quatre tests ci-dessus."""
    pm = MagicMock()
    pm.get_prompt.return_value = ("template", "Tu es un expert en anime.")
    port = MagicMock()
    port.get_recent_feedback.return_value = _retours_equilibres()
    llm = MagicMock()
    llm.generate.return_value = "  Tu es un expert du lore, cite tes sources.  "

    resultat = _boucle(
        llm=llm, pm=pm, port=port, tmp_path=tmp_path
    ).optimize_prompt_from_feedback("lore")

    assert resultat == "Tu es un expert du lore, cite tes sources."
    pm.update_system_prompt.assert_called_once_with(
        "lore", "Tu es un expert du lore, cite tes sources."
    )


def test_sans_dependances_l_optimisation_refuse_au_lieu_de_planter(tmp_path):
    boucle = DPOFeedbackLoop(data_dir=str(tmp_path))

    assert boucle.optimize_prompt_from_feedback("lore") is None
