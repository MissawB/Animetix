from unittest.mock import MagicMock

import pytest
from core.domain.services.rag.agents.scout import ScoutAgent


@pytest.fixture
def mock_llm():
    return MagicMock()


@pytest.fixture
def mock_pm():
    pm = MagicMock()
    pm.get_prompt.return_value = ("scout prompt", "scout system")
    return pm


def test_scout_agent_distill_success(mock_llm, mock_pm):
    agent = ScoutAgent(llm_service=mock_llm, prompt_manager=mock_pm)

    mock_llm.generate.return_value = "This is a condensed truth path with meaningful content and more than fifty characters."

    raw_context = "Essential context " * 100  # Long enough
    res = agent.find_truth_path("Query", None, raw_context)

    assert "meaningful content" in res
    mock_llm.generate.assert_called_once()


def test_scout_agent_fallback_on_short_response(mock_llm, mock_pm):
    agent = ScoutAgent(llm_service=mock_llm, prompt_manager=mock_pm)

    # Short response triggers fallback
    mock_llm.generate.return_value = "Too short."

    raw_context = "A" * 3000
    res = agent.find_truth_path("Query", None, raw_context)

    # Should return first 2000 chars of raw context as fallback
    assert len(res) == 2000
    assert res == raw_context[:2000]


def test_scout_agent_fallback_on_empty_response(mock_llm, mock_pm):
    agent = ScoutAgent(llm_service=mock_llm, prompt_manager=mock_pm)

    mock_llm.generate.return_value = ""

    res = agent.find_truth_path("Query", None, "Some context")
    assert res == "Some context"[:2000]


QUERY = (
    "En quoi Neon Genesis Evangelion a-t-il changé la manière dont les anime "
    "traitent la dépression et l'isolement ?"
)

HEADINGS_ONLY = """# 🧭 Truth Path — Scout Animetix

## ▸ Entité ciblée : *Neon Genesis Evangelion* (Shin Seiki Evangelion)"""

ECHO_ONLY = """# TRUTH PATH — Scout Animetix Expert

## ▸ Requête analysée
*En quoi Neon Genesis Evangelion a-t-il changé la manière dont les anime traitent la dépression et l'isolement ?*"""


@pytest.mark.parametrize("distillate", [HEADINGS_ONLY, ECHO_ONLY])
def test_a_distillation_cut_after_its_headings_falls_back_to_the_raw_context(
    mock_llm, mock_pm, distillate
):
    """Mesuré en prod le 2026-09-24 : sur cette question, le Scout a rendu
    104 caractères sur 7 438 — un titre markdown et rien d'autre, la
    génération du brain s'étant arrêtée après l'en-tête (elle repart à
    1 337 caractères à l'essai suivant : la coupe est intermittente). Le
    garde-fou ne mesurait que la longueur totale (50) : 104 passait, le
    Synthétiseur recevait un contexte sans aucun fait et répondait « la table
    de données vectorielles n'a aucun row », question facturée 6 Bx. Ce qui
    compte n'est pas la longueur mais la substance : un titre, une ligne vide
    et un écho de la requête n'en sont pas."""
    agent = ScoutAgent(llm_service=mock_llm, prompt_manager=mock_pm)
    mock_llm.generate.return_value = distillate

    raw_context = "Title: Shin Seiki Evangelion. Description: " + ("fait réel. " * 300)
    res = agent.find_truth_path(QUERY, None, raw_context)

    assert res == raw_context[:2000]


def test_a_real_distillation_is_kept_even_under_its_headings(mock_llm, mock_pm):
    agent = ScoutAgent(llm_service=mock_llm, prompt_manager=mock_pm)
    mock_llm.generate.return_value = """# Truth Path

## ▸ Shin Seiki Evangelion
- **Cadre narratif** : en 2015, les Anges attaquent Tokyo ; NERV développe les Evangelions, machines humanoïdes pilotées par des adolescents.
- **Personnage pivot** : Shinji Ikari, dont le père dirige NERV.
- **Thème** : isolement familial, responsabilité disproportionnée."""

    res = agent.find_truth_path("Query", None, "Contexte brut " * 100)

    assert "Shinji Ikari" in res
