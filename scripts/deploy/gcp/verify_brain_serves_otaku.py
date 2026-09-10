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

# Import FRERE de la barriere : `scripts/training/` n'a pas de `__init__.py`,
# et ce script peut etre lance depuis n'importe ou.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "training"))

from evaluate_otaku_adapter import detect_corruption  # noqa: E402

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


def verdict(registre: bool, corrompues: int, justes: int, total: int):
    """(code de sortie, message). Les deux axes doivent passer.

    Un tag absent est un ECHEC DUR : rien d'autre n'a de sens a mesurer, et
    c'est la panne qui a dure six semaines sans etre vue.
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
    if justes == 0:
        return 1, (
            f"NO-GO : 0/{total} sondes correctes. Le tag repond proprement mais "
            "ne sait rien du domaine -- verifier que l'adaptateur est bien "
            "applique (`ollama show <tag> --modelfile` doit porter ADAPTER)."
        )
    return 0, f"GO : tag enregistre, 0 corruption, {justes}/{total} sondes justes."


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
    args = p.parse_args(argv)

    requete = urllib.request.Request(f"{args.base_url}/health")
    with urllib.request.urlopen(requete, timeout=300) as reponse:
        sante = json.load(reponse)

    registre = tag_est_registre(sante, args.tag)
    noms = [m.get("name") for m in sante.get("models", [])]
    print(f"tags annonces : {noms}")
    print(f"tag attendu   : {args.tag} -> {'PRESENT' if registre else 'ABSENT'}")

    corrompues = justes = 0
    if registre:
        for prompt, attendu in SONDES:
            reponse = _demande(args.base_url, args.api_key, args.tag, prompt)
            motifs = detect_corruption(reponse)
            corrompues += bool(motifs)
            juste = attendu in reponse.lower()
            justes += juste
            print(f"\n  {prompt}\n    -> {reponse[:160]}")
            print(f"       juste={juste} corruption={motifs or 'aucune'}")

    code, message = verdict(registre, corrompues, justes, len(SONDES))
    print(f"\n{message}")
    return code


if __name__ == "__main__":
    sys.exit(main())
