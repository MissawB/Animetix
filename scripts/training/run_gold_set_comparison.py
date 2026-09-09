#!/usr/bin/env python3
"""Comparer le fine-tune otaku a sa base sur le gold set, via le Space.

POURQUOI CE SCRIPT PASSE PAR LE SPACE, ET PAS PAR OLLAMA.
`evaluate_otaku_adapter.py` interroge deux tags Ollama sur la machine louee.
Il n'y a plus de machine louee : les credits HF Jobs sont epuises, les quotas
GPU GCE et Vertex sont a zero, et ce poste a 8 Go de VRAM pour un modele qui
en demande 17. Le Space ZeroGPU est le SEUL GPU disponible, et il sert deja
exactement la comparaison voulue -- `answer(question, langue, compare)` rend
la reponse avec adaptateur et la reponse sans, sur les MEMES poids, la meme
invite systeme et le meme decodage glouton.

CE QUE CA CHANGE, ET IL FAUT LE DIRE : les deux reponses ne viennent pas de
deux modeles distincts mais du meme, avec `model.disable_adapter()`. C'est
methodologiquement PLUS propre que deux tags Ollama (aucune difference de
quantification ne peut se glisser dans l'ecart), mais ce n'est pas le meme
montage que la barriere du 2026-09-08 : les chiffres ne sont pas comparables
un a un avec ceux de la barriere.

LE RUN EST REPRENABLE, ET CE N'EST PAS DU LUXE.
Le quota ZeroGPU d'un compte non-PRO se compte en minutes ; 77 questions a
~48 s en font une heure. La coupure n'est pas un risque, c'est le cas nominal.
Chaque reponse est donc ecrite AU FIL DE L'EAU dans un JSONL, et un
relancement saute ce qui est deja la. Perdre une heure de GPU parce que le
resultat n'existait qu'en memoire serait la seule faute vraiment couteuse ici.
"""

import argparse
import json
import pathlib
import sys
import time

# Import FRERE : ce script vit a cote de ses deux modules de mesure, et
# scripts/training/ n'a pas de __init__.py. Meme convention que la barriere.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from answer_quality import (  # noqa: E402
    inverse_document_frequency,
    paired_comparison,
    token_f1,
    weighted_recall,
)
from evaluate_otaku_adapter import detect_corruption  # noqa: E402
from gold_set_metrics import (  # noqa: E402
    distinct_ratio,
    entity_coverage,
    format_profile,
    french_ratio,
    length_profile,
    rejects_false_premise,
    shared_opening_rate,
)

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
GOLD_SET = REPO_ROOT / "data" / "mlops" / "gold_dataset.json"
SPACE = "MissawB/otaku-expert-qwen38"
# Le Space attend le libelle du bouton radio, pas un code de langue. Le gold
# set est integralement en francais.
LANGUAGE = "Français"


def load_gold_set(path):
    """Le gold set, avec son index d'origine attache a chaque entree.

    L'index est ce qui rend le run reprenable : il identifie une question
    independamment de l'ordre dans lequel on les a posees, donc un run relance
    avec `--limit` different retrouve quand meme ce qui est deja fait.
    """
    entries = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    return [dict(entry, index=i) for i, entry in enumerate(entries)]


def load_done(out_path):
    """Index deja repondus, lus depuis le JSONL de sortie.

    Une ligne tronquee (le processus tue en pleine ecriture) est ignoree
    plutot que fatale : elle sera simplement reposee.
    """
    done = {}
    path = pathlib.Path(out_path)
    if not path.exists():
        return done
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            done[record["index"]] = record
    return done


def ask_space(client, question):
    """Les deux reponses du Space pour une question. (fine-tune, base)."""
    tuned, plain = client.predict(question, LANGUAGE, True, api_name="/answer")
    return tuned or "", plain or ""


def run(entries, out_path, space=SPACE, max_failures=3, pause=0.0):
    """Pose les questions manquantes et les ecrit au fil de l'eau.

    `max_failures` arrete le run apres trois echecs CONSECUTIFS : un quota
    epuise ne se repare pas en insistant, et continuer graverait soixante
    lignes d'erreur dans le fichier de resultats.
    """
    from gradio_client import Client

    done = load_done(out_path)
    todo = [e for e in entries if e["index"] not in done]
    print(f"{len(done)} deja fait, {len(todo)} a poser", flush=True)
    if not todo:
        return 0

    client = Client(space, verbose=False)
    failures = 0
    written = 0
    with pathlib.Path(out_path).open("a", encoding="utf-8") as fh:
        for entry in todo:
            started = time.time()
            try:
                tuned, plain = ask_space(client, entry["query"])
            except BaseException as exc:  # noqa: BLE001
                failures += 1
                print(
                    f"  [{entry['index']}] ECHEC ({failures}/{max_failures}) : {exc}",
                    file=sys.stderr,
                    flush=True,
                )
                if failures >= max_failures:
                    print(
                        f"\nArret apres {max_failures} echecs consecutifs. "
                        f"{written} reponses ecrites dans {out_path} -- "
                        "relancer la meme commande reprendra ici.",
                        file=sys.stderr,
                    )
                    return 1
                continue
            failures = 0
            elapsed = time.time() - started
            fh.write(
                json.dumps(
                    {
                        "index": entry["index"],
                        "query": entry["query"],
                        "ground_truth": entry.get("ground_truth", ""),
                        "expected_entities": entry.get("expected_entities") or [],
                        "difficulty": entry.get("difficulty"),
                        "domain": entry.get("domain"),
                        "query_type": entry.get("query_type"),
                        "finetune": tuned,
                        "base": plain,
                        "elapsed_s": round(elapsed, 1),
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
            # Vider a chaque ligne : sans ca, une coupure de quota emporte le
            # tampon, c'est-a-dire les dernieres minutes de GPU payees.
            fh.flush()
            written += 1
            print(
                f"  [{entry['index']}] {elapsed:5.1f}s  "
                f"ft={len(tuned):4d}c  base={len(plain):4d}c  "
                f"{entry['query'][:60]}",
                flush=True,
            )
            if pause:
                time.sleep(pause)
    print(f"\n{written} reponses ecrites dans {out_path}")
    return 0


# ---------------------------------------------------------------------------
# Rapport
# ---------------------------------------------------------------------------


def _mean(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else 0.0


def side_metrics(records, key, idf):
    """Toutes les mesures d'UN des deux modeles.

    `key` vaut "finetune" ou "base" : les deux cotes passent exactement par le
    meme code, sans quoi un ecart pourrait venir du mesureur et non du modele.
    """
    answers = [r[key] for r in records]
    entity = [entity_coverage(r[key], r["expected_entities"]) for r in records]
    negatives = [r for r in records if r.get("query_type") == "negative"]
    return {
        "recall": [weighted_recall(r[key], r["ground_truth"], idf) for r in records],
        "f1": [token_f1(r[key], r["ground_truth"]) for r in records],
        "entity": entity,
        "entity_measurable": sum(1 for e in entity if e is not None),
        "length": length_profile(answers),
        "format": format_profile(answers),
        "distinct2": _mean([distinct_ratio(a) for a in answers]),
        "shared_opening": shared_opening_rate(answers),
        "french": _mean([french_ratio(a) for a in answers]),
        "corrupted": sum(1 for a in answers if detect_corruption(a)),
        "rejects": (
            sum(1 for r in negatives if rejects_false_premise(r[key])) / len(negatives)
            if negatives
            else None
        ),
        "n_negative": len(negatives),
    }


def report(records):
    """Le tableau comparatif, en Markdown, sur stdout."""
    if not records:
        print("Aucune reponse : rien a rapporter.")
        return 1
    # L'IDF est calcule sur les references DE CE RUN, comme dans la barriere :
    # ce qui compte est la rarete dans ce domaine, pas dans le francais general.
    idf = inverse_document_frequency([r["ground_truth"] for r in records])
    ft = side_metrics(records, "finetune", idf)
    base = side_metrics(records, "base", idf)

    n = len(records)
    print(f"# Comparaison fine-tune / base sur le gold set ({n} questions)\n")

    recall_cmp = paired_comparison(base["recall"], ft["recall"])
    f1_cmp = paired_comparison(base["f1"], ft["f1"])

    print("## Connaissance (les deux mesures existantes)\n")
    print("| mesure | base | fine-tune | gagnees | perdues | nulles | p |")
    print("|---|---|---|---|---|---|---|")
    for label, cmp_ in (("rappel IDF", recall_cmp), ("token-F1", f1_cmp)):
        print(
            f"| {label} | {cmp_['stock_mean']:.3f} | {cmp_['finetune_mean']:.3f} | "
            f"{cmp_['wins']} | {cmp_['losses']} | {cmp_['ties']} | "
            f"{cmp_['p_value']:.4f} |"
        )

    print("\n## Justesse factuelle\n")
    print(
        f"Entites attendues citees, sur les {ft['entity_measurable']} questions "
        f"qui en portent (les {n - ft['entity_measurable']} autres sont "
        "exclues, pas comptees zero) :\n"
    )
    print("| | base | fine-tune |")
    print("|---|---|---|")
    print(
        f"| couverture des entites | {_mean(base['entity']):.3f} | "
        f"{_mean(ft['entity']):.3f} |"
    )
    if ft["rejects"] is not None:
        print(
            f"| premisse fausse refusee ({ft['n_negative']} q.) | "
            f"{base['rejects']:.3f} | {ft['rejects']:.3f} |"
        )

    print("\n## Forme\n")
    print("| | base | fine-tune |")
    print("|---|---|---|")
    rows = [
        (
            "longueur moyenne (car.)",
            f"{base['length']['chars_mean']:.0f}",
            f"{ft['length']['chars_mean']:.0f}",
        ),
        (
            "longueur mediane (car.)",
            f"{base['length']['chars_median']:.0f}",
            f"{ft['length']['chars_median']:.0f}",
        ),
        (
            "ecart-type (car.)",
            f"{base['length']['chars_stdev']:.0f}",
            f"{ft['length']['chars_stdev']:.0f}",
        ),
        (
            "mots en moyenne",
            f"{base['length']['words_mean']:.1f}",
            f"{ft['length']['words_mean']:.1f}",
        ),
        (
            "phrases en moyenne",
            f"{base['length']['sentences_mean']:.1f}",
            f"{ft['length']['sentences_mean']:.1f}",
        ),
        ("bigrammes distincts", f"{base['distinct2']:.3f}", f"{ft['distinct2']:.3f}"),
        (
            "ouverture partagee",
            f"{base['shared_opening']:.3f}",
            f"{ft['shared_opening']:.3f}",
        ),
        ("part de francais", f"{base['french']:.3f}", f"{ft['french']:.3f}"),
        (
            "reponses vides",
            f"{base['format']['empty_rate']:.3f}",
            f"{ft['format']['empty_rate']:.3f}",
        ),
        (
            "gras",
            f"{base['format']['bold_rate']:.3f}",
            f"{ft['format']['bold_rate']:.3f}",
        ),
        (
            "listes",
            f"{base['format']['bullet_rate']:.3f}",
            f"{ft['format']['bullet_rate']:.3f}",
        ),
        ("reponses corrompues", f"{base['corrupted']}/{n}", f"{ft['corrupted']}/{n}"),
    ]
    for label, b, f in rows:
        print(f"| {label} | {b} | {f} |")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--gold-set", default=str(GOLD_SET))
    p.add_argument("--out", default="otaku_gold_run.jsonl")
    p.add_argument("--space", default=SPACE)
    p.add_argument(
        "--limit",
        type=int,
        default=0,
        help="ne poser que les N premieres questions encore manquantes",
    )
    p.add_argument(
        "--report",
        action="store_true",
        help="ne rien demander au Space, rapporter ce qui est deja dans --out",
    )
    p.add_argument("--pause", type=float, default=0.0)
    args = p.parse_args(argv)

    if args.report:
        done = load_done(args.out)
        return report([done[k] for k in sorted(done)])

    entries = load_gold_set(args.gold_set)
    if args.limit:
        done = load_done(args.out)
        remaining = [e for e in entries if e["index"] not in done]
        entries = [e for e in entries if e["index"] in done] + remaining[: args.limit]
    return run(entries, args.out, space=args.space, pause=args.pause)


if __name__ == "__main__":
    sys.exit(main())
