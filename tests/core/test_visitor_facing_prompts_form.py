"""Les invites dont la sortie est AFFICHÉE TELLE QUELLE à un visiteur.

Mesuré le 2026-09-19 : le front n'a aucun rendu markdown (`react-markdown`,
`marked` absents de `package.json`) ; `CompanionChatPage.tsx:191` et
`ExpertNexusPanel.tsx:351` affichent la chaîne brute. Le chemin texte du brain
ne pose aucun plafond de jetons, et les deux modèles bakés (base et fine-tune)
émettent du gras, des listes et des titres quand rien ne le leur interdit.

Deux défauts trouvés en relisant les gabarits :

- `synthesizer_final` demandait « RÉPONDS UNIQUEMENT EN JSON » avec une
  enveloppe `{"answer": …, "sources": …}` — que RIEN ne dépouille :
  `SynthesizeProcessor` pousse les jetons bruts dans `ctx.full_answer` et vers
  le front. Un modèle obéissant montrait l'enveloppe au visiteur.
- le même gabarit était en mojibake depuis juin (`RÃ”LE : SynthÃ©tiseur`),
  20 séquences `Ã.` : l'invite principale d'Expert Nexus arrivait au modèle
  double-encodée.

Ces tests figent : UTF-8 propre, une consigne de forme, pas d'enveloppe JSON.
"""

import os
import re

import pytest
from core.domain.services.prompt_manager import PromptManager

PROMPTS_DIR = os.path.abspath(
    os.path.join(
        os.path.dirname(__file__),
        "..",
        "..",
        "backend",
        "core",
        "domain",
        "services",
        "prompts",
    )
)

# Gabarits dont la sortie est lue telle quelle par un visiteur, avec les
# arguments minimaux pour les rendre.
VISITOR_FACING = {
    "sensei_personality": dict(user_msg="u", context="c", history="h", memories="m"),
    "tsundere_personality": dict(user_msg="u", context="c", history="h", memories="m"),
    "kuudere_personality": dict(user_msg="u", context="c", history="h", memories="m"),
    "companion_custom": dict(
        user_msg="u", context="c", history="h", memories="m", persona="p"
    ),
    "synthesizer_final": dict(
        query="q",
        context="c",
        feedback=None,
        language="Français",
        thinking_instruction="",
    ),
    "synthesizer_correction": dict(
        query="q",
        context="c",
        feedback="f",
        language="Français",
        thinking_instruction="",
    ),
}

MOJIBAKE = re.compile("Ã.")  # « Â » seul est légitime (TÂCHE)


@pytest.fixture(scope="module")
def pm():
    return PromptManager(prompts_dir=PROMPTS_DIR)


@pytest.mark.parametrize("key", sorted(VISITOR_FACING))
def test_visitor_facing_templates_are_clean_utf8(pm, key):
    prompt, system = pm.get_prompt(key, **VISITOR_FACING[key])
    assert not MOJIBAKE.search(prompt + system), f"{key} est double-encodé"


@pytest.mark.parametrize("key", sorted(VISITOR_FACING))
def test_visitor_facing_templates_forbid_markdown(pm, key):
    """La consigne est dans le gabarit (pas dans le code) : elle se relit et
    se règle sans déploiement de code, et elle nomme les trois marqueurs que
    le front afficherait tels quels."""
    prompt, _ = pm.get_prompt(key, **VISITOR_FACING[key])
    assert "FORME" in prompt, f"{key} n'a pas de consigne de forme"
    for marker in ("gras", "titre", "liste"):
        assert marker in prompt, f"{key} : la consigne ne nomme pas « {marker} »"
    assert "affiché tel quel" in prompt


@pytest.mark.parametrize("key", ["synthesizer_final", "synthesizer_correction"])
def test_synthesizer_no_longer_asks_for_a_json_envelope(pm, key):
    prompt, _ = pm.get_prompt(key, **VISITOR_FACING[key])
    assert "JSON" not in prompt, f"{key} demande encore une enveloppe JSON"
    assert '"answer"' not in prompt


@pytest.mark.parametrize("key", ["synthesizer_final", "synthesizer_correction"])
def test_the_thought_tag_is_a_slot_filled_only_in_thinking_mode(pm, key):
    """Vu en prod le 2026-09-20 : « Si `thinking_mode` est activé, commence par
    `<thought>` » en dur dans le gabarit — le modèle ne sait pas si le mode est
    actif ; quand il mettait toute sa réponse dans la balise, le processeur la
    cachait et le visiteur voyait une page vide. Hors thinking_mode, aucune
    balise n'est demandée ; en thinking_mode, la consigne est injectée."""
    kwargs = dict(VISITOR_FACING[key])
    prompt, _ = pm.get_prompt(key, **kwargs)
    assert "<thought>" not in prompt
    kwargs["thinking_instruction"] = "PENSE D'ABORD entre <thought> et </thought>."
    prompt, _ = pm.get_prompt(key, **kwargs)
    assert "<thought>" in prompt


@pytest.mark.parametrize("key", ["synthesizer_final", "synthesizer_correction"])
def test_the_synthesizer_may_complete_with_its_own_knowledge_and_says_so(pm, key):
    """Tranché le 2026-09-24 : sur une question d'analyse (« en quoi Evangelion
    a-t-il changé… »), le catalogue n'a que des synopsis ; avec « UNIQUEMENT le
    contexte », le 27B refusait poliment et le visiteur payait 6 Bx pour un
    refus. Le contexte passe d'abord ; le savoir général du modèle le complète,
    et le visiteur le voit dit en toutes lettres."""
    prompt, _ = pm.get_prompt(key, **VISITOR_FACING[key])
    assert "UNIQUEMENT sur le contexte" not in prompt
    assert "d'abord" in prompt  # le contexte reste la première source
    assert "connaissances" in prompt  # le savoir du modèle est permis
    assert "au-delà du catalogue" in prompt  # et signalé au visiteur
