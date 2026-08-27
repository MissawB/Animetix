#!/usr/bin/env python3
"""Les deux depots du Hub, et le seul endroit qui sache deriver l'un de l'autre.

POURQUOI DEUX DEPOTS.
La plateforme d'entrainement retenue est Hugging Face Jobs, dont
l'environnement est EPHEMERE : tout ce qui n'est pas pousse sur le Hub
disparait a la fin du job (voir le docstring de
scripts/deploy/huggingface/hf_train_qwen35.py, qui le dit en toutes lettres --
c'est la raison pour laquelle la recette d'origine publiait a chaque
sauvegarde). Un crash ou un depassement de `--timeout` a l'heure 20 d'un run
de 15 a 40 h perdrait les 20 heures : aucun checkpoint ne survit a la machine.

Mais publier pendant l'entrainement, c'etait exactement le defaut corrige le
2026-08-27 : `hub_strategy="every_save"` envoyait un adaptateur AVANT le garde
de sante, et un adaptateur divergent atteignait le Hub.

Les deux exigences ne s'opposent que si les checkpoints et l'artefact valide
partagent un depot. On les separe :

- QUARANTAINE (`<canonique>-quarantine`) : les checkpoints y vont pendant
  l'entrainement. Rien n'y est promis, et sa carte le dit -- c'est le sens du
  mot. Le garde NaN ne la protege pas ; il n'a pas a le faire.
- CANONIQUE (`MissawB/otaku-qwen38-27b-adapter`) : atteint UNIQUEMENT par
  `scripts/training/export_otaku_adapter.sh`, apres le GO de la barriere
  d'evaluation. Aucun autre chemin du depot n'y ecrit.

UNE SEULE SOURCE.
Le nom de la quarantaine se DERIVE ici, et nulle part ailleurs. Recopie dans
le script d'entrainement ou dans l'export, il divergerait au premier
renommage du depot canonique -- et l'export promouvrait depuis un depot que
personne n'alimente, sans qu'aucune erreur ne parle. Le script shell demande
donc la valeur a ce fichier :

    QUARANTINE_REPO="$(python scripts/training/hub_repos.py --quarantine "$REPO")"

Stdlib uniquement (hors `publish_quarantine_readme`, qui recoit son client
HfApi de l'appelant) : ce module est importe en frere par le script
d'entrainement ET lance en sous-processus par un script shell.
"""

import argparse
import sys

# Le suffixe est la SEULE constante. Le nom complet de la quarantaine n'est
# ecrit nulle part, ici pas plus qu'ailleurs.
QUARANTINE_SUFFIX = "-quarantine"


def is_quarantine(repo: str) -> bool:
    """Vrai si `repo` designe deja un depot de quarantaine."""
    return repo.rsplit("/", 1)[-1].endswith(QUARANTINE_SUFFIX)


def quarantine_repo(canonical: str) -> str:
    """Le depot de quarantaine correspondant au depot canonique.

    Refuse d'en deriver un d'un depot deja en quarantaine : cela produirait un
    TROISIEME depot, et l'export promouvrait depuis un depot vide en croyant
    lire les checkpoints. Le cas se presente des qu'un `HUB_MODEL_ID` est pose
    a la main sur la quarantaine « pour tester ».
    """
    canonical = (canonical or "").strip()
    if not canonical:
        raise ValueError(
            "depot canonique vide : impossible d'en deriver une quarantaine."
        )
    if is_quarantine(canonical):
        raise ValueError(
            f"{canonical} est deja un depot de quarantaine. En deriver un "
            "autre creerait un troisieme depot, et la promotion lirait le "
            "mauvais. Passer le depot CANONIQUE."
        )
    return canonical + QUARANTINE_SUFFIX


def quarantine_readme(canonical: str) -> str:
    """La carte du depot de quarantaine.

    Ce projet a deja laisse un adaptateur corrompu publie sur le Hub pendant
    des mois, et quelqu'un a fini par le prendre pour un artefact utilisable.
    Un depot qui contient `adapter_model.safetensors` ressemble en tous points
    a un artefact servable ; seule sa carte peut dire le contraire, et elle
    doit le dire en premiere ligne, pas dans un paragraphe qu'on deroule.
    """
    quarantine = quarantine_repo(canonical)
    return f"""---
library_name: peft
tags:
- quarantine
- not-evaluated
- do-not-serve
---

# QUARANTAINE — ce contenu n'a PAS passé la barrière d'évaluation et ne doit pas être servi.

Ce dépôt (`{quarantine}`) reçoit les **checkpoints intermédiaires** d'un
entraînement en cours ou interrompu. Il existe uniquement parce que la
plateforme d'entraînement (Hugging Face Jobs) est **éphémère** : sans ces
poussées, un crash à l'heure 20 d'un run de 15 à 40 h perdrait les 20 heures.

Ce qui n'a **pas** été mesuré sur ce contenu :

- la **barrière d'évaluation** (`scripts/training/evaluate_otaku_adapter.py`),
  seul contrôle qui mesure le COMPORTEMENT — corruption de forme, exactitude
  sur un jeu retenu, divergence d'avec le modèle stock ;
- selon le moment de la poussée, le **garde de santé**
  (`scripts/training/check_adapter_sane.py`) : les checkpoints partent
  pendant l'entraînement, donc avant lui. Un adaptateur NaN ou inerte peut
  parfaitement se trouver ici.

Un adaptateur d'ici se convertit, se charge et répond **sans la moindre
erreur** — c'est précisément le mode d'échec qui a coûté des mois à ce projet.

## Où est l'artefact validé

Nulle part tant que la barrière n'a pas rendu GO. Après un GO,
`scripts/training/export_otaku_adapter.sh` promeut l'adaptateur vers
[`{canonical}`](https://huggingface.co/{canonical}) — **le seul dépôt à lire
comme un artefact validé**.

Sur un NO-GO, rien n'est promu et ce dépôt reste ce qu'il est : une trace
d'entraînement.
"""


def publish_quarantine_readme(api, canonical: str, quarantine: str) -> None:
    """Pose (ou repose) la carte de quarantaine sur le Hub.

    A APPELER DEUX FOIS, et le second appel n'est pas une precaution :
    `Trainer.push_to_hub()` appelle `create_model_card()`, qui ECRASE
    `README.md` dans `output_dir` (`open(model_card_filepath, "w")`,
    transformers/trainer.py) avant d'envoyer le dossier. Une carte posee
    seulement avant l'entrainement serait donc remplacee par la carte
    generique de TRL a la fin du run -- et le depot cesserait de se denoncer,
    en silence, exactement quand il contient le plus de choses.

    Le contenu est envoye en octets : rien n'est ecrit dans `output_dir`, donc
    rien que `create_model_card` puisse ecraser localement.
    """
    api.upload_file(
        path_or_fileobj=quarantine_readme(canonical).encode("utf-8"),
        path_in_repo="README.md",
        repo_id=quarantine,
        repo_type="model",
        commit_message="Carte de quarantaine : ce contenu n'est pas valide",
    )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--quarantine",
        metavar="CANONICAL",
        help="imprime le depot de quarantaine derive de ce depot canonique",
    )
    group.add_argument(
        "--readme",
        metavar="CANONICAL",
        help="imprime la carte du depot de quarantaine",
    )
    args = parser.parse_args(argv)

    try:
        if args.quarantine:
            print(quarantine_repo(args.quarantine))
        else:
            print(quarantine_readme(args.readme))
    except ValueError as exc:
        print(f"ERREUR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
