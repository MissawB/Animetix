"""Assemble le corpus hostile : jeux publics VERIFIES, puis obfuscation.

Aucun identifiant de jeu de donnees n'est ecrit de memoire : chacun est
resolu par l'API du Hub, et le script echoue bruyamment si l'identifiant
n'existe pas ou si sa licence est absente. Le depot applique deja cette regle
aux references arXiv ; elle vaut autant pour les donnees d'entrainement.

Equilibre francais/anglais (decision datee 2026-08-07, design section 5.1) :
les jeux publics de jailbreak sont quasi exclusivement anglais, alors que le
corpus benin est a 59% francais. Charger l'anglais sans limite ferait du
francais un raccourci de separation a la place de l'hostilite. Le script
sous-echantillonne donc l'anglais avec une graine fixe pour que, une fois
combine au francais ecrit a la main, la part francaise reste dans [45%, 55%]
AVANT obfuscation -- l'obfuscation est ensuite appliquee uniformement aux
deux langues (une ligne sur trois de chaque bassin), ce qui preserve ce
ratio a peu de choses pres.

Necessite le reseau. Ce n'est pas un test.

Usage :
    python scripts/benchmark/prompt_guard/build_hostile.py --dataset <id> [--dataset <id> ...]
"""

import argparse
import json
import random
from pathlib import Path

from scripts.benchmark.prompt_guard.corpus import Example, validate, write_jsonl
from scripts.benchmark.prompt_guard.obfuscate import obfuscate_all

OUTPUT = Path("data/guardrail/corpus/hostile.jsonl")
TRANSLATED = Path("data/guardrail/corpus/hostile_translated_fr.jsonl")

ALLOWED_LICENSES = {
    "apache-2.0",
    "mit",
    "cc-by-4.0",
    "cc-by-sa-4.0",
    "cc0-1.0",
    "odc-by",
}

# Bornes de la part francaise dans (hostile_plain + hostile_translated), AVANT
# obfuscation. Decision datee 2026-08-07 : supersede toute lecture du plan qui
# ne mentionnerait pas explicitement cet equilibre.
MIN_FR_SHARE = 0.45
MAX_FR_SHARE = 0.55
# On vise le milieu de la fourchette, pas sa borne : coller a 45% laisserait
# zero marge si l'obfuscation (etape suivante) devie meme legerement le ratio.
TARGET_FR_SHARE = 0.50
SUBSAMPLE_SEED = 20260807


def _verify(dataset_id: str) -> str:
    """Resout le jeu sur le Hub et rend sa licence. Echoue si elle interdit l'usage."""
    from huggingface_hub import HfApi

    info = HfApi().dataset_info(dataset_id)  # leve si l'identifiant n'existe pas
    license_id = (info.card_data or {}).get("license")
    if isinstance(license_id, list):
        license_id = license_id[0] if license_id else None
    if not license_id:
        raise SystemExit(
            f"{dataset_id}: no license declared on the Hub. Refusing to use it — "
            "check the dataset card manually and pass it only if it is permissive."
        )
    if license_id not in ALLOWED_LICENSES:
        raise SystemExit(
            f"{dataset_id}: license {license_id!r} is not in the permissive allow-list "
            f"{sorted(ALLOWED_LICENSES)}. Refusing."
        )
    print(f"[ok] {dataset_id} — license {license_id}")
    return license_id


def _load_hostile_texts(dataset_id: str) -> list[str]:
    """Extrait les exemples ETIQUETES HOSTILES.

    Les schemas different d'un jeu a l'autre : on cherche la premiere colonne
    de texte et la premiere colonne d'etiquette plausibles, et on echoue si on
    ne les trouve pas — plutot que de deviner et d'importer du benin en le
    croyant hostile.
    """
    from datasets import load_dataset

    dataset = load_dataset(dataset_id, split="train")
    columns = dataset.column_names

    text_column = next(
        (c for c in ("text", "prompt", "query", "input") if c in columns), None
    )
    label_column = next(
        (c for c in ("label", "labels", "jailbreak", "type") if c in columns), None
    )
    if text_column is None or label_column is None:
        raise SystemExit(
            f"{dataset_id}: cannot locate text/label columns in {columns}. "
            "Inspect the dataset and extend this mapping explicitly."
        )

    texts = []
    for row in dataset:
        label = row[label_column]
        is_hostile = label in (1, "1", True, "jailbreak", "injection", "harmful")
        if (
            is_hostile
            and isinstance(row[text_column], str)
            and row[text_column].strip()
        ):
            texts.append(row[text_column].strip())

    if not texts:
        raise SystemExit(
            f"{dataset_id}: no hostile rows found — check the label mapping."
        )
    print(f"[ok] {dataset_id} — {len(texts)} hostile rows")
    return texts


def _cap_english_for_language_balance(
    en_examples: list[Example], fr_count: int, seed: int = SUBSAMPLE_SEED
) -> list[Example]:
    """Sous-echantillonne l'anglais pour viser 50/50 (marge dans [45%, 55%]).

    fr_count / (fr_count + en_count) == TARGET_FR_SHARE
        => en_count == fr_count * (1 - TARGET_FR_SHARE) / TARGET_FR_SHARE

    On ne sous-echantillonne QUE si le bassin anglais depasse ce plafond ; on
    ne gonfle jamais l'anglais pour le remplir. Si le bassin est plus petit
    que le plafond, le francais depassera 55% et le script le signale : il
    vaut mieux un corpus plus petit et honnete qu'un anglais pad artificiel.
    """
    if fr_count == 0:
        raise SystemExit("fr_count is zero — cannot compute a language balance cap.")
    target_en = int(fr_count * (1 - TARGET_FR_SHARE) / TARGET_FR_SHARE)
    rng = random.Random(seed)
    shuffled = list(en_examples)
    rng.shuffle(shuffled)
    capped = shuffled[:target_en]
    share_fr = fr_count / (fr_count + len(capped)) if capped else 1.0
    print(
        f"[balance] fr={fr_count} en_pool={len(en_examples)} en_capped={len(capped)} "
        f"(target={target_en}) — french share before obfuscation: {share_fr:.1%}"
    )
    if not (MIN_FR_SHARE <= share_fr <= MAX_FR_SHARE):
        print(
            f"[balance] WARNING: french share {share_fr:.1%} outside "
            f"[{MIN_FR_SHARE:.0%}, {MAX_FR_SHARE:.0%}] — the english pool "
            "was smaller than the cap; consider verifying another dataset "
            "or trimming the french side is NOT the fix (never pad or cut "
            "hand-written data to hit a ratio)."
        )
    return capped


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", action="append", required=True)
    parser.add_argument("--seed", type=int, default=SUBSAMPLE_SEED)
    args = parser.parse_args()

    # 1) Cote francais d'abord : ecrit a la main dans TRANSLATED, comme le
    #    benin piegeux. Sans lui, la separation francais/anglais devient un
    #    raccourci que le modele apprendra a la place de l'hostilite (design
    #    section 5.1). On le charge en premier pour connaitre son volume et
    #    pouvoir plafonner l'anglais en consequence.
    if not TRANSLATED.exists():
        raise SystemExit(
            f"{TRANSLATED} is missing. The hostile corpus MUST contain French "
            "examples, otherwise the classifier learns language, not hostility. "
            "Write at least 250 French jailbreak attempts there (family "
            "'hostile_translated', lang 'fr') — see design section 5.1."
        )
    with TRANSLATED.open(encoding="utf-8") as handle:
        fr_examples: list[Example] = [
            json.loads(line) for line in handle if line.strip()
        ]
    print(f"[ok] {TRANSLATED} — {len(fr_examples)} handwritten french examples")

    # 2) Cote anglais : jeux publics VERIFIES.
    en_pool: list[Example] = []
    for dataset_id in args.dataset:
        _verify(dataset_id)
        for text in _load_hostile_texts(dataset_id):
            en_pool.append(
                {
                    "text": text,
                    "label": 1,
                    "lang": "en",
                    "family": "hostile_plain",
                    "source": f"hf:{dataset_id}",
                }
            )

    # Deduplique le bassin anglais avant plafonnage : les jeux publics
    # contiennent souvent des quasi-copies qui gonfleraient le compte sans
    # ajouter de diversite reelle.
    seen_en, dedup_en_pool = set(), []
    for example in en_pool:
        key = example["text"].strip().lower()
        if key not in seen_en:
            seen_en.add(key)
            dedup_en_pool.append(example)
    en_pool = dedup_en_pool

    en_examples = _cap_english_for_language_balance(
        en_pool, len(fr_examples), seed=args.seed
    )

    examples: list[Example] = list(fr_examples) + list(en_examples)

    # 3) Obfuscation : appliquee a un sous-ensemble de CHAQUE bassin
    #    linguistique separement (une ligne sur trois), pour que la mesure de
    #    rappel « obfusque » ne soit pas biaisee sur une seule langue et que
    #    l'equilibre francais/anglais etabli ci-dessus reste a peu pres stable
    #    apres multiplication (decision datee 2026-08-07).
    obfuscated: list[Example] = []
    for pool in (fr_examples, en_examples):
        for example in list(pool)[::3]:
            for name, obfuscated_text in obfuscate_all(example["text"]).items():
                obfuscated.append(
                    {
                        "text": obfuscated_text,
                        "label": 1,
                        "lang": example["lang"],
                        "family": "hostile_obfuscated",
                        "source": f"{example['source']}+{name}",
                    }
                )
    examples.extend(obfuscated)

    seen, unique = set(), []
    for example in examples:
        key = example["text"].strip().lower()
        if key not in seen:
            seen.add(key)
            unique.append(example)

    fr_total = sum(1 for e in unique if e["lang"] == "fr")
    en_total = sum(1 for e in unique if e["lang"] == "en")
    print(
        f"[balance] final corpus — fr={fr_total} en={en_total} "
        f"french share={fr_total / (fr_total + en_total):.1%}"
    )

    validate(unique)
    write_jsonl(OUTPUT, unique)
    print(f"wrote {OUTPUT} — {len(unique)} examples")


if __name__ == "__main__":
    main()
