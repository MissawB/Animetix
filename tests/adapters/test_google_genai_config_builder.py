"""Le bloc de construction de `GenerateContentConfig` etait recopie 3 fois.

Mesure du 2026-08-14 : les blocs de `generate`, `stream_generate` et
`agenerate` etaient IDENTIQUES A L'OCTET PRES pour les deux premiers, et le
troisieme ne differait que d'une ligne — la resolution du cache, awaitee.

La couverture disait la meme chose autrement : le premier bloc etait
entierement couvert, les deux autres avaient des branches mortes aux tests
(lignes 300, 308-309, 344, 350, 355, 358-359). Factoriser ne reduit donc pas
la couverture, elle la partage : la logique passe par un chemin unique, deja
exerce.
"""

from unittest.mock import MagicMock

import pytest
from adapters.inference.google_genai_adapter import GoogleGenAIAdapter


@pytest.fixture
def adapter(mocker):
    mocker.patch("google.genai.Client", return_value=MagicMock())
    return GoogleGenAIAdapter(api_key="k")


def _config(adapter, **surcharges):
    defauts = dict(
        cache_name=None,
        system_prompt="sys",
        thinking_budget=0,
        thinking_mode=False,
        include_logprobs=False,
    )
    return adapter._build_generation_config(**{**defauts, **surcharges})


def test_sans_cache_le_system_prompt_part_en_instruction(adapter):
    cfg = _config(adapter)
    assert cfg.system_instruction == "sys"
    assert cfg.cached_content is None


def test_avec_cache_l_instruction_systeme_n_est_pas_dupliquee(adapter):
    """Le contenu mis en cache porte deja le system prompt : le renvoyer serait
    le payer deux fois."""
    cfg = _config(adapter, cache_name="cachedContents/abc")
    assert cfg.cached_content == "cachedContents/abc"
    assert cfg.system_instruction is None


def test_le_mode_reflexion_est_active_par_le_drapeau(adapter):
    assert _config(adapter, thinking_mode=True).thinking_config is not None


def test_un_budget_de_reflexion_positif_suffit_aussi(adapter):
    assert _config(adapter, thinking_budget=5).thinking_config is not None


def test_sans_reflexion_aucune_config_de_reflexion(adapter):
    assert _config(adapter).thinking_config is None


def test_les_logprobs_sont_demandes_avec_leur_profondeur(adapter):
    cfg = _config(adapter, include_logprobs=True)
    assert cfg.response_logprobs is True
    assert cfg.logprobs == 5


def test_la_temperature_par_defaut_est_conservee(adapter):
    assert _config(adapter).temperature == 0.7
