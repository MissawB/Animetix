#!/usr/bin/env python3
"""Barriere d'evaluation : le fine-tune est-il servable ?

En juillet, l'adaptateur otaku a ete decouvert corrompu APRES avoir ete servi.
Ce script est ce qui manquait. Il tourne sur la machine louee, ou les deux tags
peuvent etre charges successivement -- JAMAIS sur l'instance de production, ou
2 x 16,8 GiB ne tiennent pas sur une carte de 22,0.
"""

import argparse
import json
import math
import pathlib
import re
import sys
import urllib.request

# Import FRERE (pas `scripts.training.held_out`) : ce script est lance
# directement sur la machine louee, ou sys.path[0] est scripts/training et ou
# il n'existe aucun __init__.py -- meme raison, et meme piege, que l'import de
# check_adapter_sane dans train_otaku_qwen38.py.
#
# Le nom du fichier, sa taille minimale et le nom de son producteur vivent
# dans held_out.py, importe AUSSI par le script d'entrainement : une seule
# source, pas deux constantes qu'un garde regex doit maintenir egales.
from held_out import (  # noqa: E402
    HELD_OUT_DEFAULT,
    HeldOutUnusable,
    load_held_out_prompts,
    resolve_held_out,
)

HELD_OUT_SAMPLES = 40

__all__ = [
    "HELD_OUT_DEFAULT",
    "HeldOutUnusable",
    "load_held_out_prompts",
    "resolve_held_out",
]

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
# SOURCE UNIQUE du nom du tag fine-tune. Il etait ecrit en dur ici comme defaut
# de `--finetune`, et AUCUN script du depot ne le creait : la barriere serait
# partie en 404 Ollama a l'heure 25 -- un 404 que rien en aval ne distingue
# d'une panne de service.
# `scripts/training/register_otaku_tag.sh` demande cette valeur en lancant ce
# script avec `--print-finetune-tag`, plutot que de la recopier. Derive du tag
# stock, lui-meme lu dans deploy/Dockerfile.llm : renommer la base renomme le
# fine-tune, et la barriere continue de comparer les deux bons tags.
FINETUNE_TAG = f"otaku-{STOCK_TAG}"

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
        # `think: False` -- ET C'EST LE TEMOIN QU'IL SAUVE.
        #
        # La famille Qwen3 raisonne : `/api/generate` met la sortie dans
        # `thinking` et laisse `response` VIDE tant que le raisonnement n'est
        # pas fini. Avec `num_predict: 200`, le stock brulait ses 200 jetons a
        # reflechir et rendait une chaine vide.
        #
        # Mesure sur le job 6a9fbcba (2026-09-08) : le temoin a rendu TROIS
        # reponses vides sur trois, marque 0/3, et le fine-tune 3/3. Le GO
        # etait donc rendu contre un modele qu'on n'avait jamais laisse
        # parler. Le fine-tune, lui, repondait -- il a ete entraine a repondre
        # directement.
        "think": False,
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
        payload = json.load(res)
    answer = payload.get("response", "")
    if answer.strip():
        return answer
    # REPLI SUR `thinking`. Si un modele ignore `think: False` -- ou si une
    # version d'Ollama cesse de l'honorer -- tout ce qu'il a produit est la.
    # Mieux vaut mesurer un raisonnement que mesurer du vide : le vide passe
    # les regles comparatives du verdict sans rien dire.
    return payload.get("thinking", "") or answer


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


def score(base_url: str, model: str) -> tuple[int, int, list[str]]:
    """(reponses correctes, reponses corrompues, reponses) sur les sondes.

    Les REPONSES sont rendues, pas seulement les compteurs : sans elles, la
    barriere ne peut pas constater que le fine-tune dit autre chose que le
    stock -- et un adaptateur qui ne change rien passait GO.
    """
    correct = corrupted = 0
    answers: list[str] = []
    for prompt, expected in PROBES:
        answer = ask(base_url, model, prompt)
        answers.append(answer)
        flags = detect_corruption(answer)
        ok = any(e in answer.lower() for e in expected)
        correct += ok
        corrupted += bool(flags)
        print(f"  [{model}] {prompt}\n    -> {answer[:160]}")
        print(f"       correct={ok} corruption={flags or 'aucune'}")
    return correct, corrupted, answers


def _normalise(answer: str) -> str:
    """Un saut de ligne de plus n'est pas une preuve que l'adaptateur agit."""
    return " ".join(answer.split())


def count_divergences(stock_answers: list[str], ft_answers: list[str]) -> int:
    """Nombre de sondes ou le fine-tune ne dit PAS la meme chose que le stock.

    Les deux tags sont interroges a `temperature 0` et `seed 0` : a modele
    identique, la reponse est identique. Une divergence nulle sur toutes les
    sondes n'est donc pas une coincidence -- c'est un adaptateur sans effet.
    """
    if len(stock_answers) != len(ft_answers):
        raise ValueError(
            f"{len(stock_answers)} reponses du stock contre {len(ft_answers)} du "
            "fine-tune : comparer des listes de tailles differentes compterait "
            "des divergences la ou il manque simplement une reponse."
        )
    return sum(
        _normalise(a) != _normalise(b)
        for a, b in zip(stock_answers, ft_answers, strict=True)
    )


# Taux de base MESURE du detecteur sur du francais d'expert plausible. Cinq
# phrases, quatre signalees : "Episodes:12", "Classement:3", "saison2",
# "Gundam0079" (seule "note 8,74" passe, grace au lookbehind sur les
# decimales). Le regex ne peut pas faire mieux sans dictionnaire -- "saison2"
# est formellement identique a "Eikichi1", la signature de juillet. On retient
# donc un taux prudent de l'ordre de 10 % sur des reponses longues.
_FALSE_POSITIVE_RATE = 0.10
# Deux ecarts-types : la probabilite qu'un ecart de bruit pur depasse la marge
# tombe a ~5 %. A un ecart-type ce serait ~15 %, a zero (l'ancien
# `ft_bad > stock_bad`) c'etait ~50 % -- deux modeles EQUIVALENTS rendaient
# NO-GO une fois sur deux, et 25 h de GPU se jouaient a pile ou face.
_MARGIN_SIGMAS = 2.0


def corruption_margin(total_responses: int) -> int:
    """Ecart de corruption au-dela duquel le fine-tune est vraiment plus sale.

    Deux modeles equivalents ne rendent pas le MEME nombre de reponses
    signalees : chaque reponse est un tirage, et l'ecart entre deux tirages
    binomiaux de meme loi a pour ecart-type `sqrt(2 n p (1-p))`. Sur les 43
    reponses de la barriere (3 sondes + 40 retenues) avec p ~ 0,10, cet
    ecart-type vaut ~2,8 : une tolerance ZERO transformait le go/no-go en
    tirage au sort.

    La marge absorbe ce bruit, pas une panne : en juillet la corruption
    touchait la quasi-totalite des reponses, soit un ecart d'un ordre de
    grandeur au-dessus.
    """
    n = max(total_responses, 1)
    sigma = math.sqrt(2 * n * _FALSE_POSITIVE_RATE * (1 - _FALSE_POSITIVE_RATE))
    return max(1, math.ceil(_MARGIN_SIGMAS * sigma))


def mute_probes(model: str, answers: list) -> list:
    """Les sondes ou `model` n'a RIEN dit. Une comparaison a du silence n'en
    est pas une.

    POURQUOI CE CONTROLE EXISTE -- job 6a9fbcba, 2026-09-08. Le temoin a rendu
    trois reponses vides sur trois. Les trois regles de `verdict` ont alors ete
    satisfaites, dont DEUX par vacuite :

        ft_ok < stock_ok        ->  3 < 0, faux : le muet marque zero
        divergent_probes <= 0   ->  3 > 0 : diverger d'un silence est gratuit

    et "stock : 0/43 corrompues" etait le meme artefact -- une chaine vide ne
    porte aucun motif de corruption. La barriere n'avait aucun controle sur la
    VIVACITE de son propre temoin, et rendait donc un GO qui ne comparait rien.
    """
    return [index for index, answer in enumerate(answers) if not (answer or "").strip()]


def verdict(
    stock_ok: int,
    stock_bad: int,
    ft_ok: int,
    ft_bad: int,
    total_responses: int,
    divergent_probes: int,
) -> tuple[int, str]:
    """(code de sortie, message) du go/no-go.

    Les DEUX axes sont comparatifs. `ft_bad > 0` rendait NO-GO des qu'une seule
    reponse portait un motif, meme quand le stock en portait autant : la
    barriere ne pouvait pas constater que le mode d'echec vient de la BASE et
    non du fine-tune -- `stock_bad` etait d'ailleurs calcule sans jamais servir.
    Un modele peut etre correct ET corrompu dans sa formulation, c'etait le cas
    en juillet : les deux conditions restent independantes.

    `total_responses` et `divergent_probes` sont OBLIGATOIRES, sans valeur par
    defaut : un parametre optionnel laisserait le trou grand ouvert pour tout
    appelant qui l'oublie, et c'est precisement par omission que le controle
    de divergence manquait.
    """
    margin = corruption_margin(total_responses)
    if ft_bad > stock_bad + margin:
        return 1, (
            f"NO-GO : le fine-tune est plus corrompu que le stock "
            f"({ft_bad} contre {stock_bad}, marge de bruit tolere : {margin} "
            f"sur {total_responses} reponses)."
        )
    if ft_ok < stock_ok:
        return 1, (
            f"NO-GO : le fine-tune fait moins bien que le stock "
            f"({ft_ok} contre {stock_ok})."
        )
    # Les deux axes ci-dessus sont COMPARATIFS : un fine-tune strictement
    # identique au stock les satisfait tous les deux -- il n'est ni moins bon
    # ni plus sale. Mesure : verdict(3, 0, 3, 0) rendait GO. C'est la
    # discipline que le probe local s'est inventee pour lui-meme (la mutation
    # `lora_B x 50`, parce qu'une sortie identique est ambigue entre
    # « applique » et « ignore en silence ») et qui n'avait pas ete reportee
    # ici. Les deux tags sont interroges a temperature 0 et seed 0 : a modele
    # identique la reponse est identique, donc zero divergence n'est pas une
    # coincidence.
    if divergent_probes <= 0:
        return 1, (
            "NO-GO : le fine-tune repond EXACTEMENT comme le stock sur toutes "
            "les sondes (0 divergence). Deux causes, deux enquetes opposees : "
            "soit l'adaptateur est INERTE (rien appris -- relire le rapport de "
            "scripts/training/check_adapter_sane.py sur le run, section "
            "lora_B), soit Ollama l'IGNORE (l'ADAPTER n'est pas applique -- "
            "relire le Modelfile enregistre par `ollama show <tag> "
            "--modelfile`). Dans les deux cas, servir ce tag reviendrait a "
            "servir la base sous un autre nom."
        )
    return 0, "GO : le fine-tune est servable."


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--base-url", default="http://127.0.0.1:11434")
    p.add_argument("--stock", default=STOCK_TAG)
    p.add_argument("--finetune", default=FINETUNE_TAG)
    p.add_argument("--held-out", default=HELD_OUT_DEFAULT)
    p.add_argument("--held-out-samples", type=int, default=HELD_OUT_SAMPLES)
    # Les deux tags, imprimables, pour que les scripts shell les LISENT au lieu
    # de les recopier (register_otaku_tag.sh). Traites avant toute autre chose :
    # ces deux drapeaux ne touchent ni au reseau ni au jeu retenu.
    p.add_argument("--print-finetune-tag", action="store_true")
    p.add_argument("--print-stock-tag", action="store_true")
    args = p.parse_args(argv)

    if args.print_finetune_tag:
        print(args.finetune)
        return 0
    if args.print_stock_tag:
        print(args.stock)
        return 0

    # AVANT tout appel reseau : rien ne sert de charger 2 x 16,8 GiB pour
    # decouvrir ensuite que la moitie de la barriere n'a pas ses donnees.
    # Absent, vide, ou plus petit que demande : trois facons de perdre l'axe
    # corruption, toutes muettes avant ce garde (voir held_out.py).
    try:
        held_out = resolve_held_out(args.held_out, args.held_out_samples)
    except HeldOutUnusable as exc:
        print(f"ERREUR: {exc}", file=sys.stderr)
        return 2

    print("== stock ==")
    stock_ok, stock_probe_bad, stock_answers = score(args.base_url, args.stock)

    # LE TEMOIN DOIT PARLER, et on le verifie AVANT d'interroger le fine-tune :
    # inutile de payer la moitie restante d'une comparaison qui ne comparera
    # rien. Code 2 -- panne de HARNAIS -- et surtout pas 1 : un NO-GO dit que
    # l'adaptateur a ete juge, celui-ci dit qu'il ne l'a pas ete.
    muets = mute_probes(args.stock, stock_answers)
    if muets:
        print(
            f"ERREUR: le temoin {args.stock} n'a rien repondu sur "
            f"{len(muets)}/{len(stock_answers)} sondes (indices {muets}).\n"
            "  Une comparaison a du silence n'en est pas une : le temoin muet "
            "marque zero, donc `ft_ok < stock_ok` et le controle de divergence "
            "passent tous deux SANS RIEN MESURER.\n"
            "  Piste connue : la famille Qwen3 raisonne, et `/api/generate` "
            "laisse `response` vide tant que le raisonnement dure. La requete "
            "pose deja `think: False` ; si le modele l'ignore, augmenter "
            "`num_predict` ou verifier le TEMPLATE du tag "
            f"(`ollama show {args.stock} --modelfile`).",
            file=sys.stderr,
        )
        return 2

    stock_bad = stock_probe_bad + score_corruption(args.base_url, args.stock, held_out)
    print("== fine-tune ==")
    ft_ok, ft_probe_bad, ft_answers = score(args.base_url, args.finetune)
    ft_bad = ft_probe_bad + score_corruption(args.base_url, args.finetune, held_out)

    # « L'adaptateur change-t-il quelque chose ? » -- la question que les deux
    # axes comparatifs ne posent pas, et qu'un adaptateur inerte passait.
    divergent = count_divergences(stock_answers, ft_answers)

    total = len(PROBES) + len(held_out)
    print(
        f"\nstock     : {stock_ok}/{len(PROBES)} corrects, {stock_bad}/{total} corrompues"
    )
    print(f"fine-tune : {ft_ok}/{len(PROBES)} corrects, {ft_bad}/{total} corrompues")
    print(
        f"divergence: {divergent}/{len(PROBES)} sondes ou le fine-tune repond "
        "autre chose que le stock"
    )

    code, message = verdict(
        stock_ok,
        stock_bad,
        ft_ok,
        ft_bad,
        total_responses=total,
        divergent_probes=divergent,
    )
    print(f"\n{message}")
    return code


if __name__ == "__main__":
    sys.exit(main())
