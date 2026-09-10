#!/usr/bin/env python3
"""Le jeu retenu : un seul endroit qui sait son nom, sa taille et son producteur.

Le jeu retenu est le PREMIER element de la barriere d'evaluation (spec §2) :
2 % du dataset, mis de cote avant l'entrainement, jamais vu par le modele.
C'est lui qui donne de la puissance statistique sur l'axe ou juillet a
echoue -- la corruption de forme -- avec des dizaines de reponses reelles au
lieu des trois sondes a reponse connue.

Ce module existe parce que trois facons de le perdre etaient toutes MUETTES :

1. Un fichier VIDE rendait `[]`. La barriere imprimait « 0/0 corrompues » puis
   GO : zero reponse examinee, verdict positif.
2. Un fichier de 5 lignes quand on en demandait 40 rendait 5. La puissance
   tombait d'un facteur 8 sans qu'aucune ligne de log ne le dise.
3. `probe_ollama_adapter.sh` lance le script d'entrainement en `SMOKE=1`, qui
   ecrit son jeu retenu depuis un split de `dataset.select(range(256))` : cinq
   exemples tires des lignes D'ENTRAINEMENT. Ecrits au chemin du vrai jeu
   retenu, ils l'ecrasent -- et rejouer le probe apres le run reel transforme
   la barriere en cinq questions apprises par coeur.

Il n'importe QUE la bibliotheque standard : la barriere ne fait que des
requetes HTTP, elle n'a aucune raison d'installer torch/trl/datasets.
"""

import argparse
import json
import os
import random

# Doit rester le nom que le script d'entrainement ecrit et que la barriere
# lit. Les deux importent CETTE constante ; il n'y a pas de seconde copie a
# faire deriver.
HELD_OUT_DEFAULT = "otaku-heldout.jsonl"

# LE SECOND DOMICILE du jeu retenu, et il vit ici avec le reste de ce qui le
# decrit -- nom du fichier, taille minimale, producteur. Le recopier dans la
# recette en ferait deux constantes a maintenir egales.
#
# Un DATASET et PRIVE, deliberement : publier un jeu d'evaluation a cote de
# l'artefact qu'il juge invite le run suivant a s'entrainer dessus, et un jeu
# retenu contamine ne mesure plus rien tout en ressemblant exactement a un jeu
# sain. Ce n'est donc PAS le depot canonique.
HELD_OUT_REPO = "MissawB/otaku-heldout"
# Chemin DISTINCT pour la fumee. Un run de fumee ne produit pas un jeu retenu :
# il produit cinq lignes tirees de son propre echantillon d'entrainement.
SMOKE_HELD_OUT_DEFAULT = "otaku-heldout-smoke.jsonl"
# Nomme dans chaque message d'erreur : sans lui, « jeu retenu introuvable »
# n'apprend a personne ou aller le chercher.
PRODUCER = "scripts/training/train_otaku_qwen38.py (HELD_OUT_PATH)"


class HeldOutUnusable(RuntimeError):
    """Le jeu retenu ne peut pas servir de base a un go/no-go."""


def held_out_path(smoke: bool, override: str | None = None) -> str:
    """Chemin ou ecrire/lire le jeu retenu.

    `override` (typiquement `os.getenv("HELD_OUT_PATH")`) l'emporte toujours,
    mais une chaine vide n'est pas un choix : une variable d'environnement
    posee a vide ne doit pas envoyer le fichier dans le repertoire courant.
    """
    if override:
        return override
    return SMOKE_HELD_OUT_DEFAULT if smoke else HELD_OUT_DEFAULT


def count_examples(path) -> int:
    """Nombre de lignes non vides de `path`, 0 si le fichier n'existe pas."""
    if not os.path.exists(path):
        return 0
    with open(path, encoding="utf-8") as fh:
        return sum(1 for line in fh if line.strip())


def refuse_to_clobber(path, new_count: int) -> None:
    """Interdit de remplacer un jeu retenu par un plus petit.

    Second filet, pour le cas ou `HELD_OUT_PATH` est pose a la main sur le
    chemin du vrai jeu : 788 exemples ne se laissent pas remplacer par les 5
    d'un run de fumee.
    """
    existing = count_examples(path)
    if existing > new_count:
        raise HeldOutUnusable(
            f"{path} contient deja {existing} exemples et on s'apprete a n'en "
            f"ecrire que {new_count}. Refus d'ecraser un jeu retenu plus grand : "
            "une barriere posee sur le plus petit des deux mesure moins que ce "
            "qu'elle croit. Choisir un autre chemin (HELD_OUT_PATH) ou effacer "
            "le fichier sciemment."
        )


def read_prompts(path) -> list[str]:
    """Le premier tour utilisateur de chaque ligne du JSONL.

    Le fichier est ecrit par le script d'entrainement au format
    conversationnel de TRL. La reponse de reference ne sert pas ici : cet axe
    de la barriere mesure la FORME, pas les faits.
    """
    prompts: list[str] = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            for message in json.loads(line).get("messages", []):
                if message.get("role") == "user":
                    prompts.append(message["content"])
                    break
    return prompts


def read_examples(path) -> list:
    """Les triplets (systeme, question, reference) de chaque ligne du JSONL.

    POURQUOI LE SYSTEME VOYAGE AVEC LA QUESTION.
    `train_otaku_qwen38.py` choisit le prompt systeme PAR EXEMPLE selon sa
    langue (`SYSTEM_EN if item["language"] == "English" else SYSTEM_FR`). La
    barriere, elle, imposait SYSTEM_FR a tout le monde. Mesure le 2026-09-08 :
    le jeu retenu porte 362 exemples anglais et 426 francais -- pres de la
    MOITIE des questions etaient donc posees dans un regime que le modele n'a
    jamais vu a l'entrainement, et la barriere imputait l'ecart au modele.

    POURQUOI LA REFERENCE, QUI NE SERVAIT A RIEN.
    `read_prompts` la jetait : l'axe corruption ne mesure que la forme. Mais
    l'axe des FAITS reposait sur trois sondes notees par sous-chaine, quand 788
    reponses de reference dormaient dans ce meme fichier. Toute la puissance
    statistique qui manquait etait deja sur le disque.
    """
    examples = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            messages = json.loads(line).get("messages", [])
            by_role = {}
            for message in messages:
                by_role.setdefault(message.get("role"), message.get("content", ""))
            question = by_role.get("user", "")
            reference = by_role.get("assistant", "")
            # Une ligne sans question OU sans reference ne peut pas etre notee.
            # On la saute plutot que de la compter comme un zero : un zero
            # ferait baisser les DEUX modeles et diluerait l'ecart qu'on mesure.
            if question and reference:
                examples.append(
                    {
                        "system": by_role.get("system", ""),
                        "prompt": question,
                        "reference": reference,
                    }
                )
    return examples


def load_held_out_examples(path, count: int, seed: int = 0) -> list:
    """`count` triplets du jeu retenu, tires de facon deterministe.

    MEME GRAINE que `load_held_out_prompts`, et c'est voulu : les deux axes
    portent alors sur les MEMES questions. Un tirage different ferait mesurer
    la corruption sur un echantillon et les faits sur un autre, et un ecart
    entre les deux axes deviendrait indiscernable d'un ecart d'echantillonnage.
    """
    examples = read_examples(path)
    random.Random(seed).shuffle(examples)
    return examples[:count]


def load_held_out_prompts(path, count: int, seed: int = 0) -> list[str]:
    """`count` questions du jeu retenu, tirees de facon deterministe.

    Ne juge pas la taille : c'est `resolve_held_out` qui tranche. Un go/no-go
    rendu apres 25 h de GPU ne doit pas dependre de l'echantillon tombe ce
    jour-la, d'ou le tirage a graine fixe.
    """
    prompts = read_prompts(path)
    random.Random(seed).shuffle(prompts)
    return prompts[:count]


def resolve_held_out(path, count: int, seed: int = 0) -> list[str]:
    """Les questions du jeu retenu, ou `HeldOutUnusable`.

    `[]` uniquement sur renoncement EXPLICITE (`count <= 0`). Une barriere qui
    se rabat silencieusement sur trois questions codees en dur quand le
    fichier manque, se vide ou retrecit, c'est exactement la barriere qui a
    laisse passer juillet.
    """
    if count <= 0:
        print(
            "AVERTISSEMENT: jeu retenu explicitement saute -- la barriere perd "
            "sa puissance statistique sur l'axe corruption."
        )
        return []

    if not os.path.exists(path):
        raise HeldOutUnusable(
            f"jeu retenu introuvable ({path}). Il est ecrit par {PRODUCER} a la "
            "fin du decoupage. Le recuperer depuis la machine d'entrainement, "
            "ou renoncer sciemment avec --held-out-samples 0."
        )

    prompts = load_held_out_prompts(path, count, seed=seed)
    if not prompts:
        raise HeldOutUnusable(
            f"jeu retenu vide ({path}) : aucune question exploitable. Produit "
            f"par {PRODUCER}. Un fichier vide rendait `[]` sans un mot, et la "
            "barriere imprimait « 0/0 corrompues » avant de rendre GO -- zero "
            "reponse examinee, verdict positif."
        )
    if len(prompts) < count:
        raise HeldOutUnusable(
            f"jeu retenu trop petit ({path}) : {len(prompts)} questions "
            f"disponibles pour {count} demandees. Produit par {PRODUCER}. "
            "Rendre le plus petit des deux silencieusement, c'est rendre un "
            "go/no-go sur une mesure qu'on croit avoir faite. Recuperer le "
            "fichier complet, ou baisser --held-out-samples sciemment."
        )
    return prompts


def resolve_held_out_examples(path, count: int, seed: int = 0) -> list:
    """Les TRIPLETS du jeu retenu, avec les memes refus que `resolve_held_out`.

    Meme garde, meme graine, meme `count` : les deux axes de la barriere
    portent donc exactement sur les memes questions. Deux echantillons
    differents rendraient tout ecart entre corruption et connaissance
    indiscernable d'un ecart de tirage.

    On REUTILISE `resolve_held_out` pour les refus plutot que de les recopier :
    trois messages d'erreur maintenus en double auraient fini par diverger, et
    c'est precisement dans ces messages que vit ce que la barriere a appris de
    juillet.
    """
    prompts = resolve_held_out(path, count, seed=seed)
    if not prompts:
        return []
    examples = load_held_out_examples(path, count, seed=seed)
    if len(examples) != len(prompts):
        raise HeldOutUnusable(
            f"{len(examples)} exemples notables pour {len(prompts)} questions "
            f"dans {path} : des lignes portent une question sans reponse de "
            "reference. Les deux axes ne mesureraient plus le meme echantillon."
        )
    return examples


def main(argv=None) -> int:
    """Le nom du fichier, pour les scripts shell.

    `export_otaku_adapter.sh` doit savoir sous quel nom le jeu retenu voyage
    avec l'adaptateur en quarantaine. Le recopier la-bas creerait une seconde
    constante a maintenir egale -- exactement ce que ce module existe pour
    eviter.
    """
    parser = argparse.ArgumentParser(description="Le jeu retenu, nomme une fois.")
    parser.add_argument("--print-default-name", action="store_true")
    args = parser.parse_args(argv)
    if args.print_default_name:
        print(HELD_OUT_DEFAULT)
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
