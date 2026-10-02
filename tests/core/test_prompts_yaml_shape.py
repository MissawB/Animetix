"""Chaque entrée de `prompts.yaml` est une paire `template` / `system_prompt`.

Constaté le 2026-10-02 : `vs_battle_ai_generator` est un bloc `|` ; son
`system_prompt` et toute l'entrée `vn_script_generation` avaient glissé de deux
espaces et faisaient partie du TEXTE du prompt. Le YAML restait valide, rien ne
cassait au chargement : les personnages sans fiche wiki de l'Arène recevaient
un prompt de Visual Novel collé au leur, et `vn_script_generation` n'existait
plus pour `visual_novel_service`.
"""

from pathlib import Path

import yaml

PROMPTS = (
    Path(__file__).resolve().parents[2]
    / "backend/core/domain/services/prompts/prompts.yaml"
)


def _entrees():
    return yaml.safe_load(PROMPTS.read_text(encoding="utf-8"))


def test_aucune_entree_n_avale_une_cle_dans_son_texte():
    fautifs = []
    for nom, entree in _entrees().items():
        if not isinstance(entree, dict) or not isinstance(entree.get("template"), str):
            continue
        for ligne in entree["template"].splitlines():
            cle = ligne.strip().split(":", 1)[0]
            if cle in ("system_prompt", "template") and ligne.strip().startswith(
                cle + ":"
            ):
                fautifs.append(f"{nom}: « {ligne.strip()[:60]} »")
    assert not fautifs, "clé YAML avalée dans un template :\n" + "\n".join(fautifs)


def test_les_prompts_de_l_arene_et_du_visual_novel_existent():
    entrees = _entrees()
    for nom in ("vs_battle_ai_generator", "vs_battle_parser", "vn_script_generation"):
        assert set(entrees[nom]) >= {"template", "system_prompt"}, nom
