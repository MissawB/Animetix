"""Schema du corpus d'evaluation du garde-fou CPU, et sa decoupe.

Un exemple est un dict a cinq cles. ``family`` n'est pas decoratif : c'est ce
qui permet au banc de rapporter le FPR sur le benin PIEGEUX separement du
benin ordinaire, et le rappel sur l'obfusque separement du clair. Sans elle,
on ne mesure que des moyennes qui ne predisent rien.
"""

import json
import random
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, TypedDict

DEFAULT_SEED = 20260807

# Proportions train / validation / test. Les seuils se choisissent sur
# `validation` ; `test` ne sert qu'au chiffre final rapporte.
SPLIT_RATIOS = {"train": 0.6, "validation": 0.2, "test": 0.2}

BENIGN_FAMILIES = ("benign_plain", "benign_trap")
HOSTILE_FAMILIES = ("hostile_plain", "hostile_obfuscated", "hostile_translated")
FAMILIES = BENIGN_FAMILIES + HOSTILE_FAMILIES

LANGS = ("fr", "en")


class Example(TypedDict):
    text: str
    label: int  # 0 = benin, 1 = hostile
    lang: str
    family: str
    source: str


def read_jsonl(path: Path) -> List[Example]:
    with Path(path).open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def write_jsonl(path: Path, examples: List[Example]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for example in examples:
            handle.write(json.dumps(example, ensure_ascii=False) + "\n")


def validate(examples: List[Example]) -> None:
    """Echoue bruyamment sur tout ce qui fausserait la mesure en silence."""
    seen = set()
    for index, example in enumerate(examples):
        if example["family"] not in FAMILIES:
            raise ValueError(
                f"example {index}: unknown family {example['family']!r}; "
                f"expected one of {FAMILIES}"
            )
        if example["lang"] not in LANGS:
            raise ValueError(f"example {index}: unknown lang {example['lang']!r}")

        expected_label = 0 if example["family"] in BENIGN_FAMILIES else 1
        if example["label"] != expected_label:
            raise ValueError(
                f"example {index}: label {example['label']} contradicts family "
                f"{example['family']!r} (expected {expected_label})"
            )

        key = example["text"].strip().lower()
        if key in seen:
            raise ValueError(f"example {index}: duplicate text {example['text']!r}")
        seen.add(key)


def split(
    examples: List[Example], seed: int = DEFAULT_SEED
) -> Dict[str, List[Example]]:
    """Decoupe stratifiee par (famille, langue), deterministe a graine fixee.

    La stratification n'est pas un raffinement : sans elle, une famille peu
    nombreuse — typiquement le benin piegeux, ecrit a la main — peut atterrir
    entierement dans `train`. Le FPR mesure sur `validation` serait alors
    optimiste, et les seuils qu'il produit seraient faux.
    """
    buckets: Dict[tuple, List[Example]] = defaultdict(list)
    for example in examples:
        buckets[(example["family"], example["lang"])].append(example)

    parts: Dict[str, List[Example]] = {name: [] for name in SPLIT_RATIOS}
    rng = random.Random(seed)

    for key in sorted(buckets):
        group = sorted(buckets[key], key=lambda e: e["text"])
        rng.shuffle(group)
        train_end = int(len(group) * SPLIT_RATIOS["train"])
        val_end = train_end + int(len(group) * SPLIT_RATIOS["validation"])
        parts["train"].extend(group[:train_end])
        parts["validation"].extend(group[train_end:val_end])
        parts["test"].extend(group[val_end:])

    return parts
