"""Ce qu'une table d'attributs `fine:` change -- et ce qu'elle ne peut pas changer.

Pendant du plafond de `ceiling.py`, applique cette fois a l'espace `fine:`. La
question posee le 2026-08-16 etait : la table de 11 regles de
`expand_akinetix_fine_attributes` est-elle trop etroite, et l'elargir
debloquerait-il le jeu ?

La reponse est non, et elle ne depend pas du catalogue. Un trait derive des
tags/genres est une fonction DETERMINISTE d'attributs deja portes par la
signature : deux oeuvres qu'aucune question ne separait avant en recoivent
exactement les memes, et restent confondues. Le plafond --
`signatures distinctes / N` -- est donc rigoureusement invariant, quel que soit
le nombre de regles. Mesure sur les quatre catalogues servis : identique au
centieme pres entre « sans fine: », « le fichier actuel » et « 30 traits
derives ».

La seule ligne ou `fine:` fait bouger le plafond est Game (93,6 % contre
92,6 %), et c'est l'exception qui confirme la regle : Game ne porte AUCUN tag,
donc ses traits ne sont pas derives -- ce sont des restes du pipeline LLM sur
les biographies de personnages
(`backend/pipeline/characters/extract_akinetix_attributes.py`), la seule source
capable d'ajouter de l'information exterieure aux tags.

Rapport : docs/analysis/2026-08-16-akinetix-fine-attributes-refutation.md

Usage :
    python scripts/benchmark/akinetix_eig/fine_regimes.py --media-types Anime Game
"""

import argparse
import os
import sys
from typing import Dict, FrozenSet, Iterable, List, Sequence, Set

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
for _path in (
    _ROOT,
    os.path.join(_ROOT, "backend"),
    os.path.join(_ROOT, "backend", "api"),
):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from core.domain.services.akinetix.attributes import item_attribute_set  # noqa: E402
from core.domain.services.akinetix.question_formatter import (  # noqa: E402
    is_valid_micro_tag,
)

from scripts.benchmark.akinetix_eig import catalog as catalog_mod  # noqa: E402
from scripts.benchmark.akinetix_eig.ceiling import win_rate_ceiling  # noqa: E402

# La table ELARGIE qui a servi de contre-epreuve : 30 traits au lieu de 11,
# tous choisis dans la bande 5-60 % des signaux reellement mesures sur les
# quatre catalogues (en dessous une question tranche 1 contre 99, au-dessus
# elle n'informe pas). Elle est conservee ici parce que c'est elle qui rend le
# resultat negatif reproductible : sans la table, « on a essaye d'elargir » ne
# se verifie pas.
WIDE_RULES: Dict[str, Set[str]] = {
    # --- les 11 en service ---
    "utilise_la_magie": {"magic", "witch", "mahou shoujo", "magie"},
    "possede_des_super_pouvoirs": {"super power", "superhero"},
    "est_un_lyceen": {"school", "school club"},
    "porte_une_epee": {"swordplay"},
    "pratique_un_art_martial": {"martial arts"},
    "pilote_un_mecha": {"mecha"},
    "est_une_fille": {"female protagonist"},
    "est_un_garcon": {"male protagonist"},
    "evolue_dans_un_autre_monde": {"isekai"},
    "affronte_des_demons": {"demons", "devil"},
    "est_un_vampire": {"vampire"},
    # --- les 19 ajouts de la contre-epreuve ---
    "vit_une_histoire_d_amour": {"romance", "love triangle"},
    "fait_rire": {"comedy", "slapstick", "surreal comedy", "parody"},
    "vit_un_drame": {"drama", "tragedy"},
    "part_a_l_aventure": {"adventure"},
    "evolue_dans_un_monde_futuriste": {"sci-fi", "science-fiction", "cyberpunk"},
    "cotoie_le_surnaturel": {"supernatural", "urban fantasy"},
    "enquete": {"mystery", "detective", "crime"},
    "fait_du_sport": {"sports"},
    "est_un_anti_heros": {"anti-hero"},
    "cherche_a_se_venger": {"revenge"},
    "vit_a_une_epoque_historique": {"historical"},
    "part_en_guerre": {"war", "military"},
    "grandit": {"coming of age"},
    "fait_partie_d_un_groupe": {"ensemble cast", "found family"},
    "est_un_adulte": {"primarily adult cast"},
    "est_un_adolescent": {"primarily teen cast"},
    "affronte_l_horreur": {"horror", "gore"},
    "se_reincarne": {"reincarnation"},
    "vit_en_ville": {"urban"},
}


def item_signal(item: Dict) -> Set[str]:
    """Le signal sur lequel une regle de derivation se declenche.

    Genres et tags valides, en minuscules. C'est volontairement le MEME filtre
    (`is_valid_micro_tag`) que celui d'``item_tags`` : la demonstration ne tient
    que si le signal derive est un sous-ensemble de ce qui devient deja
    `tag:`/`genre:` dans la signature.
    """
    signal = {str(genre).lower() for genre in (item.get("genres") or [])}
    raw = list(item.get("tags") or []) + list(item.get("micro_tags") or [])
    signal |= {str(tag).lower() for tag in raw if is_valid_micro_tag(tag)}
    return signal


def derive_traits(items: Iterable[Dict], rules: Dict[str, Set[str]]) -> Dict:
    """Table `fine:` derivee, au format que ``item_attribute_set`` consomme.

    Cle = l'``id`` de la fiche (le catalogue servi expose l'id AniList sous ce
    nom, cf. ``_to_dict`` du depot Django). Une fiche qu'aucune regle n'attrape
    n'entre pas dans la table, comme le fait la commande en service.
    """
    derived: Dict[str, Dict[str, bool]] = {}
    for item in items:
        signal = item_signal(item)
        traits = {key: True for key, triggers in rules.items() if signal & triggers}
        if traits:
            derived[str(item.get("id"))] = traits
    return derived


def signatures_for(items: Sequence[Dict], fine: Dict) -> List[FrozenSet[str]]:
    """Signatures des fiches exploitables, comme ``_prepare_classical_data``.

    Une fiche sans aucun attribut est ecartee du pool par le moteur : la garder
    ici gonflerait le denominateur du plafond avec des oeuvres que le jeu ne
    propose jamais.
    """
    signatures = [frozenset(item_attribute_set(item, fine)) for item in items]
    return [signature for signature in signatures if signature]


def compare_regimes(media_type: str, difficulty: str, substrate: str = "sql") -> Dict:
    """Plafond sous les trois regimes, sur un substrat unique donc comparable."""
    sub = catalog_mod.load_substrate(media_type, difficulty, substrate)
    regimes = {
        "sans": {},
        "actuel": sub.fine_attributes,
        "derive30": derive_traits(sub.items, WIDE_RULES),
    }
    measured = {}
    for name, fine in regimes.items():
        signatures = signatures_for(sub.items, fine)
        measured[name] = {
            "items": len(signatures),
            "signatures": len(set(signatures)),
            "ceiling": win_rate_ceiling(signatures),
        }
    return {
        "media_type": media_type,
        "difficulty": difficulty,
        "source": sub.source,
        "regimes": measured,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--media-types", nargs="+", default=["Anime"])
    parser.add_argument(
        "--difficulties",
        nargs="+",
        default=sorted(catalog_mod.DIFFICULTY_RANK),
        choices=sorted(catalog_mod.DIFFICULTY_RANK),
    )
    parser.add_argument("--substrate", default="sql", choices=("sql", "json"))
    args = parser.parse_args(argv)

    for media_type in args.media_types:
        for difficulty in args.difficulties:
            result = compare_regimes(media_type, difficulty, args.substrate)
            head = f"{media_type:>6}/{difficulty:<11} ({result['source']})"
            cells = " | ".join(
                f"{name} {stats['ceiling']:6.2%} ({stats['signatures']} sign.)"
                for name, stats in result["regimes"].items()
            )
            print(f"{head} | {cells}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
