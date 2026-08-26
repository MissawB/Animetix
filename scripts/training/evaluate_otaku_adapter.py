#!/usr/bin/env python3
"""Barriere d'evaluation : le fine-tune est-il servable ?

En juillet, l'adaptateur otaku a ete decouvert corrompu APRES avoir ete servi.
Ce script est ce qui manquait. Il tourne sur la machine louee, ou les deux tags
peuvent etre charges successivement -- JAMAIS sur l'instance de production, ou
2 x 16,8 GiB ne tiennent pas sur une carte de 22,0.
"""

import argparse
import json
import os
import pathlib
import random
import re
import sys
import urllib.request

# Doit rester egal a HELD_OUT_PATH dans scripts/training/train_otaku_qwen38.py :
# c'est ce script-la qui produit le fichier. Le garde
# tests/mlops/test_train_otaku_qwen38.py echoue si les deux divergent.
HELD_OUT_DEFAULT = "otaku-heldout.jsonl"
HELD_OUT_SAMPLES = 40

_DOCKERFILE_LLM = (
    pathlib.Path(__file__).resolve().parents[2] / "deploy" / "Dockerfile.llm"
)


def _dockerfile_arg(name: str, fallback: str) -> str:
    """Valeur d'un `ARG` de deploy/Dockerfile.llm, sinon `fallback`.

    Le tag stock est le TEMOIN de la barriere : le recopier a la main dans ce
    script ET dans le probe garantit qu'un jour la barriere comparera le
    fine-tune a un modele que l'image ne sert plus. On lit donc la source.
    Le repli reste explicite pour rendre le script lancable hors du depot ;
    tests/deploy/test_probe_matches_the_llm_image.py echoue s'il diverge.
    """
    try:
        text = _DOCKERFILE_LLM.read_text(encoding="utf-8")
    except OSError:
        print(
            f"AVERTISSEMENT: {_DOCKERFILE_LLM} illisible -- repli sur {fallback}",
            file=sys.stderr,
        )
        return fallback
    match = re.search(rf"^ARG {name}=(\S+)", text, re.MULTILINE)
    if match is None:
        print(
            f"AVERTISSEMENT: ARG {name} absent du Dockerfile -- repli sur {fallback}",
            file=sys.stderr,
        )
        return fallback
    return match.group(1)


STOCK_TAG = _dockerfile_arg("OLLAMA_MODEL", "qwen3.8:27b")

# Signature reelle de juillet : des chiffres colles A LA FIN d'un mot long
# ("Eikichi1", "moins1400", "incontournable22"), ou colles apres une
# ponctuation (":23"). Le seuil de 4 lettres est ce qui distingue un mot
# corrompu d'un sigle legitime du domaine -- "OP2", "ED1", "S2", "4K" sont du
# vocabulaire anime courant, pas de la corruption. La branche
# chiffre-puis-lettre a ete retiree pour la meme raison : elle attrapait
# "1er episode" et "2e saison".
#
# La branche ponctuation exclut les chiffres ENCADRES par des chiffres
# (lookbehind `(?<![0-9])`) : "note 8,5", "12,000 exemplaires", "23:30 sur
# Tokyo MX" sont des decimales, des groupements de milliers et des heures --
# du vocabulaire courant pour un expert qui cite une note ou une grille de
# diffusion, pas la signature de juillet. Sans cette exclusion, un adaptateur
# sain se faisait refuser des qu'il citait un chiffre.
_GLUED_DIGITS = re.compile(r"(?:[A-Za-zÀ-ÿ]{4,}[0-9])|(?:(?<![0-9])[:,;][0-9])")

# ---------------------------------------------------------------------------
# La barriere a DEUX axes, et le partage n'est evident dans aucun des deux :
#
# - le JEU RETENU (2 % du dataset, mis de cote avant l'entrainement, jamais vu
#   par le modele) donne de la PUISSANCE STATISTIQUE sur l'axe ou juillet a
#   echoue : la corruption de forme. Des dizaines de reponses reelles au lieu
#   de trois, sur des questions du domaine et non choisies apres coup. Il ne
#   peut PAS noter la justesse : personne ne sait juger automatiquement une
#   reponse libre.
# - les SONDES a reponse connue verifient les FAITS. Elles sont peu nombreuses
#   par construction -- il faut connaitre la reponse -- donc sans puissance sur
#   la forme.
#
# Retirer l'un des deux rend la barriere aveugle a une moitie du mode d'echec
# de juillet, qui etait a la fois faux ET malforme.
# ---------------------------------------------------------------------------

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


# Duplique depuis scripts/training/train_otaku_qwen38.py (SYSTEM_FR). L'importer
# ferait charger torch, trl, trackio et bitsandbytes -- des gigaoctets de
# dependances qu'une barriere qui ne fait que des requetes HTTP n'a aucune
# raison d'installer. Le garde
# tests/mlops/test_otaku_corruption_detector.py::test_the_system_prompt_matches_the_training_one_verbatim
# echoue si les deux chaines divergent.
SYSTEM_FR = (
    "Tu es Animetix, un expert absolu de la culture otaku, des mangas et des "
    "anime japonais. Tu reponds de maniere tres complete et precise en francais."
)


def build_request_body(model: str, prompt: str) -> dict:
    """Corps de `/api/generate`. Isole pour etre verifiable sans reseau.

    - `temperature` et `seed` sont FIXES : Ollama echantillonne a 0.8 par
      defaut, donc un go/no-go rendu apres 25 h de GPU pouvait basculer entre
      deux executions de la meme barriere.
    - `system` est celui de l'entrainement : chaque exemple porte SYSTEM_FR et
      la production en pose un. Sans systeme, la barriere mesurait le modele
      sur un regime qu'il n'a jamais vu.
    """
    return {
        "model": model,
        "prompt": prompt,
        "system": SYSTEM_FR,
        "stream": False,
        "options": {"num_predict": 200, "temperature": 0, "seed": 0},
    }


def ask(base_url: str, model: str, prompt: str) -> str:
    body = json.dumps(build_request_body(model, prompt)).encode()
    req = urllib.request.Request(
        f"{base_url}/api/generate",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=180) as res:
        return json.load(res).get("response", "")


def load_held_out_prompts(path, count: int, seed: int = 0) -> list[str]:
    """`count` questions du jeu retenu, tirees de facon deterministe.

    Le fichier est le JSONL ecrit par train_otaku_qwen38.py : une ligne par
    exemple, au format conversationnel de TRL. On n'en garde que le premier
    tour utilisateur -- c'est la question ; la reponse de reference ne sert pas
    ici (voir le partage des roles documente plus haut : cet axe mesure la
    forme, pas les faits).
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
    # Tirage FIXE : un go/no-go rendu apres 25 h de GPU ne doit pas dependre de
    # l'echantillon tombe ce jour-la.
    random.Random(seed).shuffle(prompts)
    return prompts[:count]


def resolve_held_out(path, count: int) -> list[str] | None:
    """Questions du jeu retenu, `[]` si renoncement explicite, `None` si arret.

    Une barriere qui se rabat silencieusement sur trois questions codees en dur
    quand le fichier manque, c'est exactement la barriere qui a laisse passer
    juillet. L'absence est donc un ARRET, pas un repli -- sauf demande explicite
    par `--held-out-samples 0`.
    """
    if count <= 0:
        print(
            "AVERTISSEMENT: jeu retenu explicitement saute -- la barriere perd "
            "sa puissance statistique sur l'axe corruption."
        )
        return []
    if not os.path.exists(path):
        return None
    return load_held_out_prompts(path, count)


def score_corruption(base_url: str, model: str, prompts: list[str]) -> int:
    """Nombre de reponses corrompues sur `prompts` (jeu retenu)."""
    corrupted = 0
    for prompt in prompts:
        answer = ask(base_url, model, prompt)
        flags = detect_corruption(answer)
        corrupted += bool(flags)
        if flags:
            print(f"  [{model}] {prompt[:80]}\n    -> {answer[:160]}")
            print(f"       corruption={flags}")
    print(f"  [{model}] jeu retenu : {corrupted}/{len(prompts)} corrompues")
    return corrupted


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


def verdict(stock_ok: int, stock_bad: int, ft_ok: int, ft_bad: int) -> tuple[int, str]:
    """(code de sortie, message) du go/no-go.

    Les DEUX axes sont comparatifs. `ft_bad > 0` rendait NO-GO des qu'une seule
    reponse portait un motif, meme quand le stock en portait autant : la
    barriere ne pouvait pas constater que le mode d'echec vient de la BASE et
    non du fine-tune -- `stock_bad` etait d'ailleurs calcule sans jamais servir.
    Un modele peut etre correct ET corrompu dans sa formulation, c'etait le cas
    en juillet : les deux conditions restent independantes.
    """
    if ft_bad > stock_bad:
        return 1, (
            f"NO-GO : le fine-tune est plus corrompu que le stock "
            f"({ft_bad} contre {stock_bad})."
        )
    if ft_ok < stock_ok:
        return 1, (
            f"NO-GO : le fine-tune fait moins bien que le stock "
            f"({ft_ok} contre {stock_ok})."
        )
    return 0, "GO : le fine-tune est servable."


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--base-url", default="http://127.0.0.1:11434")
    p.add_argument("--stock", default=STOCK_TAG)
    p.add_argument("--finetune", default="otaku-qwen3.8:27b")
    p.add_argument("--held-out", default=HELD_OUT_DEFAULT)
    p.add_argument("--held-out-samples", type=int, default=HELD_OUT_SAMPLES)
    args = p.parse_args(argv)

    # AVANT tout appel reseau : rien ne sert de charger 2 x 16,8 GiB pour
    # decouvrir ensuite que la moitie de la barriere n'a pas ses donnees.
    held_out = resolve_held_out(args.held_out, args.held_out_samples)
    if held_out is None:
        print(
            f"ERREUR: jeu retenu introuvable ({args.held_out}). Il est ecrit par "
            f"scripts/training/train_otaku_qwen38.py (HELD_OUT_PATH) a la fin du "
            f"decoupage. Le recuperer depuis la machine d'entrainement, ou "
            f"renoncer sciemment avec --held-out-samples 0.",
            file=sys.stderr,
        )
        return 2

    print("== stock ==")
    stock_ok, stock_probe_bad = score(args.base_url, args.stock)
    stock_bad = stock_probe_bad + score_corruption(args.base_url, args.stock, held_out)
    print("== fine-tune ==")
    ft_ok, ft_probe_bad = score(args.base_url, args.finetune)
    ft_bad = ft_probe_bad + score_corruption(args.base_url, args.finetune, held_out)

    total = len(PROBES) + len(held_out)
    print(
        f"\nstock     : {stock_ok}/{len(PROBES)} corrects, {stock_bad}/{total} corrompues"
    )
    print(f"fine-tune : {ft_ok}/{len(PROBES)} corrects, {ft_bad}/{total} corrompues")

    code, message = verdict(stock_ok, stock_bad, ft_ok, ft_bad)
    print(f"\n{message}")
    return code


if __name__ == "__main__":
    sys.exit(main())
