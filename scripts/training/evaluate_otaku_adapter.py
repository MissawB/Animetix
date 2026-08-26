#!/usr/bin/env python3
"""Barriere d'evaluation : le fine-tune est-il servable ?

En juillet, l'adaptateur otaku a ete decouvert corrompu APRES avoir ete servi.
Ce script est ce qui manquait. Il tourne sur la machine louee, ou les deux tags
peuvent etre charges successivement -- JAMAIS sur l'instance de production, ou
2 x 16,8 GiB ne tiennent pas sur une carte de 22,0.
"""

import argparse
import json
import re
import sys
import urllib.request

# Signature reelle de juillet : des chiffres colles A LA FIN d'un mot long
# ("Eikichi1", "moins1400", "incontournable22"), ou colles apres une
# ponctuation (":23"). Le seuil de 4 lettres est ce qui distingue un mot
# corrompu d'un sigle legitime du domaine -- "OP2", "ED1", "S2", "4K" sont du
# vocabulaire anime courant, pas de la corruption. La branche
# chiffre-puis-lettre a ete retiree pour la meme raison : elle attrapait
# "1er episode" et "2e saison".
_GLUED_DIGITS = re.compile(r"(?:[A-Za-zÀ-ÿ]{4,}[0-9])|(?:[:,;][0-9])")

# Questions a reponse connue. La premiere est celle sur laquelle juillet a
# echoue : elle reste en tete, comme temoin.
PROBES = [
    ("Qui est le heros de Chainsaw Man ?", ["denji"]),
    ("Qui a cree Naruto ?", ["kishimoto"]),
    ("Dans quel studio a ete produit Cowboy Bebop ?", ["sunrise"]),
]


def detect_corruption(text: str) -> list[str]:
    """Motifs de corruption trouves dans `text`. Liste vide = propre."""
    found = []
    if _GLUED_DIGITS.search(text):
        found.append("digits_glued_to_words")
    return found


def ask(base_url: str, model: str, prompt: str) -> str:
    body = json.dumps(
        {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "options": {"num_predict": 200},
        }
    ).encode()
    req = urllib.request.Request(
        f"{base_url}/api/generate",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=180) as res:
        return json.load(res).get("response", "")


def score(base_url: str, model: str) -> tuple[int, int]:
    """(reponses correctes, reponses corrompues) sur les sondes."""
    correct = corrupted = 0
    for prompt, expected in PROBES:
        answer = ask(base_url, model, prompt)
        flags = detect_corruption(answer)
        ok = any(e in answer.lower() for e in expected)
        correct += ok
        corrupted += bool(flags)
        print(f"  [{model}] {prompt}\n    -> {answer[:160]}")
        print(f"       correct={ok} corruption={flags or 'aucune'}")
    return correct, corrupted


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--base-url", default="http://127.0.0.1:11434")
    p.add_argument("--stock", default="qwen3.8:27b")
    p.add_argument("--finetune", default="otaku-qwen3.8:27b")
    args = p.parse_args()

    print("== stock ==")
    stock_ok, stock_bad = score(args.base_url, args.stock)
    print("== fine-tune ==")
    ft_ok, ft_bad = score(args.base_url, args.finetune)

    print(f"\nstock     : {stock_ok}/{len(PROBES)} corrects, {stock_bad} corrompues")
    print(f"fine-tune : {ft_ok}/{len(PROBES)} corrects, {ft_bad} corrompues")

    # Go/no-go. Deux conditions, pas une : un modele peut etre correct ET
    # corrompu dans sa formulation, c'etait le cas en juillet.
    if ft_bad > 0:
        print("\nNO-GO : corruption detectee dans les reponses du fine-tune.")
        return 1
    if ft_ok < stock_ok:
        print("\nNO-GO : le fine-tune fait moins bien que le stock.")
        return 1
    print("\nGO : le fine-tune est servable.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
