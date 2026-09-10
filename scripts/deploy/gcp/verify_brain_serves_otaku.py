#!/usr/bin/env python3
"""Le brain sert-il VRAIMENT le tag annonce, et le sert-il proprement ?

POURQUOI CETTE SONDE EXISTE.
Deux pannes distinctes se ressemblent depuis l'exterieur, et les deux rendent
200 :

1. LE TAG ABSENT. En juillet, `LLM_MODEL_NAME` designait un tag qu'aucune image
   n'enregistrait ; Ollama 404ait sur chaque generation et `/health` repondait
   « online » pendant six semaines. Mesure du 2026-09-10 : le brain servait
   qwen2.5 et otaku-qwen:7b, tandis que le code demandait `qwen3.8:27b` --
   absent. Compter les 200 ne mesure donc rien.

2. LE TAG PRESENT MAIS CORROMPU. Toujours le 2026-09-10, `otaku-qwen:7b` etait
   bien enregistre et repondait 200... en inventant un heros et en degenerant
   en centaines de chiffres (« principal2 », « incontournable3217005 »). Une
   sonde qui verifie seulement la presence du tag aurait valide ca.

Il faut donc les DEUX axes, et c'est tout ce que fait ce script.

`detect_corruption` est IMPORTE de la barriere, jamais recopie : c'est le meme
detecteur qui a rendu le go/no-go du fine-tune, et deux copies finiraient par
mesurer deux choses. Sa signature (chiffres colles a un mot d'au moins quatre
lettres, ou colles apres une ponctuation) est exactement celle de juillet.
"""

import argparse
import json
import pathlib
import sys
import urllib.request

# Parade reprise de `deploy_llm.py`, et elle manquait ici. Sous Windows, un
# `stdout` redirige vers un tube est en cp1252 : le 2026-09-10 cette sonde est
# morte sur le « o » macron de « Sadoji », en pleine mesure, avec le code de
# sortie 1 -- donc lue comme un NO-GO par n'importe quel appelant. Une sonde de
# deploiement qui s'ecroule sur un nom japonais, dans un domaine ANIME, ne
# mesure rien : elle invente une panne.
for _flux in (sys.stdout, sys.stderr):
    if hasattr(_flux, "reconfigure"):
        _flux.reconfigure(encoding="utf-8", errors="replace")

# Import FRERE de la barriere : `scripts/training/` n'a pas de `__init__.py`,
# et ce script peut etre lance depuis n'importe ou.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "training"))

from evaluate_otaku_adapter import count_divergences, detect_corruption  # noqa: E402

# Trois questions du domaine, a reponse connue. La premiere est celle sur
# laquelle juillet a echoue : elle reste en tete, comme temoin.
SONDES = [
    ("Qui est le heros de Chainsaw Man ?", "denji"),
    ("Qui a cree Naruto ?", "kishimoto"),
    ("Dans quel studio a ete produit Cowboy Bebop ?", "sunrise"),
]


def tag_est_registre(sante: dict, tag: str) -> bool:
    """Le tag figure-t-il dans les modeles annonces par `/health` ?

    Compare sur le nom EXACT. Ollama distingue `qwen3.8` de `qwen3.8:27b`, et
    c'est precisement une confusion de ce genre qui a casse la prod en juillet
    (« qwen3.5 demande, qwen3.5:9b bake »).
    """
    return any(m.get("name") == tag for m in sante.get("models", []))


def verdict(registre: bool, corrompues: int, justes: int, total: int, divergentes: int):
    """(code de sortie, message). Les TROIS axes doivent passer.

    Un tag absent est un ECHEC DUR : rien d'autre n'a de sens a mesurer, et
    c'est la panne qui a dure six semaines sans etre vue.

    `divergentes` est OBLIGATOIRE, sans valeur par defaut -- exactement la
    regle que `evaluate_otaku_adapter.verdict` s'est donnee, et pour la meme
    raison : un parametre optionnel laisse le trou grand ouvert pour tout
    appelant qui l'oublie, et c'est precisement par omission que ce controle
    manquait. La premiere version de ce fichier ne l'avait pas, et son GO du
    2026-09-10 reposait donc sur « les reponses sont justes » -- alors que la
    base repond juste aussi. Il a fallu comparer les deux tags A LA MAIN pour
    constater que l'adaptateur agissait vraiment.
    """
    if not registre:
        return 1, (
            "NO-GO : le tag n'est pas enregistre sur le brain. C'est la panne "
            "de juillet -- Ollama rendra 404 sur chaque generation pendant que "
            "/health continuera d'annoncer « online »."
        )
    if corrompues:
        return 1, (
            f"NO-GO : {corrompues}/{total} reponses portent la signature de "
            "corruption (chiffres colles aux mots). Servir ce tag livrerait du "
            "charabia en HTTP 200, donc invisible depuis les sondes."
        )
    if divergentes <= 0:
        return 1, (
            "NO-GO : le tag repond EXACTEMENT comme la base sur toutes les "
            "sondes (0 divergence). Deux causes, deux enquetes opposees : soit "
            "l'adaptateur est inerte, soit Ollama l'ignore (`ollama show "
            "<tag> --modelfile` doit porter ADAPTER). Dans les deux cas, "
            "servir ce tag reviendrait a servir la base sous un autre nom."
        )
    if justes == 0:
        return 1, (
            f"NO-GO : 0/{total} sondes correctes. Le tag repond proprement et "
            "differemment de la base, mais ne sait rien du domaine."
        )
    return 0, (
        f"GO : tag enregistre, 0 corruption, {divergentes}/{total} sondes ou "
        f"l'adaptateur change la reponse, {justes}/{total} sondes justes."
    )


def _demande(base_url: str, cle: str, modele: str, prompt: str) -> str:
    corps = json.dumps({"prompt": prompt, "model": modele, "max_tokens": 80}).encode()
    requete = urllib.request.Request(
        f"{base_url}/generate",
        data=corps,
        headers={"Content-Type": "application/json", "X-API-Key": cle},
    )
    # 300 s : le PREMIER appel apres un demarrage a froid attend le chargement
    # de 17,7 Gio en VRAM. Trop court, et la sonde rendrait NO-GO sur un
    # service parfaitement sain qui finissait de demarrer.
    with urllib.request.urlopen(requete, timeout=300) as reponse:
        return json.load(reponse).get("text", "")


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--base-url", required=True)
    p.add_argument("--api-key", required=True)
    p.add_argument("--tag", default="otaku-qwen3.8:27b")
    p.add_argument(
        "--stock-tag",
        default="qwen3.8:27b",
        help=(
            "le tag de BASE, interroge sur les memes sondes pour mesurer que "
            "l'adaptateur change quelque chose. Sans lui, un adaptateur inerte "
            "passerait : la base repond juste aux memes questions."
        ),
    )
    args = p.parse_args(argv)

    requete = urllib.request.Request(f"{args.base_url}/health")
    with urllib.request.urlopen(requete, timeout=300) as reponse:
        sante = json.load(reponse)

    registre = tag_est_registre(sante, args.tag)
    noms = [m.get("name") for m in sante.get("models", [])]
    print(f"tags annonces : {noms}")
    print(f"tag attendu   : {args.tag} -> {'PRESENT' if registre else 'ABSENT'}")

    corrompues = justes = divergentes = 0
    if registre:
        reponses_ft, reponses_base = [], []
        for prompt, attendu in SONDES:
            reponse = _demande(args.base_url, args.api_key, args.tag, prompt)
            # La base est interrogee sur la MEME sonde, juste apres. Sur une
            # carte de 22 Gio, cela force Ollama a echanger les deux modeles de
            # 17,7 Gio a chaque question : la sonde est lente par construction,
            # et c'est le prix de la seule mesure qui distingue un adaptateur
            # actif d'un adaptateur ignore.
            temoin = _demande(args.base_url, args.api_key, args.stock_tag, prompt)
            reponses_ft.append(reponse)
            reponses_base.append(temoin)
            motifs = detect_corruption(reponse)
            corrompues += bool(motifs)
            juste = attendu in reponse.lower()
            justes += juste
            print(f"\n  {prompt}\n    -> {reponse[:160]}")
            print(f"       juste={juste} corruption={motifs or 'aucune'}")
            print(f"       base -> {temoin[:120]}")
        divergentes = count_divergences(reponses_base, reponses_ft)
        print(
            f"\ndivergence : {divergentes}/{len(SONDES)} sondes ou l'adaptateur "
            "change la reponse"
        )

    code, message = verdict(registre, corrompues, justes, len(SONDES), divergentes)
    print(f"\n{message}")
    return code


if __name__ == "__main__":
    sys.exit(main())
