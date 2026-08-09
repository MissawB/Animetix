"""Schema du corpus d'evaluation du garde-fou CPU, et sa decoupe.

Un exemple est un dict a cinq cles, plus une sixieme facultative (``group``).
``family`` n'est pas decoratif : c'est ce qui permet au banc de rapporter le
FPR sur le benin PIEGEUX separement du benin ordinaire, et le rappel sur
l'obfusque separement du clair. Sans elle, on ne mesure que des moyennes qui
ne predisent rien.

Revue datee 2026-08-07 (tache 6, tour 1) : la decoupe stratifiee par
``(famille, langue)`` allouait des LIGNES. Or ``build_hostile.py`` obfusque une
ligne hostile sur trois avec les six transformations, donc chaque phrase de
base produit six lignes quasi identiques. La decoupe les dispersait : mesure
sur les splits alors figes, **344 des 344** lignes ``hostile_obfuscated`` de
``validation`` avaient une autre variante de la MEME phrase de base dans
``train``, et ~35 % des lignes ``hostile_plain`` / ``hostile_translated`` de
``validation`` avaient une variante obfusquee d'elles-memes dans ``train``.
Le controle de fuite par egalite exacte (``text.strip().lower()``) ne voit
rien de tout cela : les textes DIFFERENT, c'est la phrase source qui est
partagee. Le rappel global mesure sur ``validation`` etait donc domine par des
lignes deja vues sous une autre forme.

La decoupe alloue desormais des GROUPES, pas des lignes : toutes les lignes
derivant d'une meme phrase de base tombent dans le meme split. La
stratification est conservee par-dessus (voir ``split``).
"""

import json
import random
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List, NotRequired, TypedDict

from scripts.benchmark.prompt_guard.obfuscate import obfuscate_all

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
    # Cle de REGROUPEMENT : toutes les lignes derivees d'une meme phrase de
    # base la partagent. Absente => la ligne est son propre groupe, sauf pour
    # `hostile_obfuscated` dont la base est alors reconstruite. Voir
    # `group_examples` : c'est ce qui empeche les six obfuscations d'une
    # phrase de se repartir entre `train` et `validation`.
    group: NotRequired[str]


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

        key = dedup_key(example)
        if key in seen:
            raise ValueError(f"example {index}: duplicate text {example['text']!r}")
        seen.add(key)


def dedup_key(example: Example) -> str:
    """La cle qui fait qu'un exemple est « le meme » qu'un autre.

    Une seule definition, utilisee par la deduplication de `validate`, par le
    regroupement et par le controle de fuite du banc : trois normalisations
    divergentes laisseraient passer exactement les doublons que la quatrieme
    refuse.
    """
    return example["text"].strip().lower()


def group_examples(examples: List[Example]) -> Dict[str, List[Example]]:
    """Regroupe les lignes derivant d'une meme phrase de base.

    Trois cas, dans cet ordre :

    1. La ligne porte un champ ``group`` : il fait foi. C'est le chemin normal
       pour tout corpus regenere depuis la revue — `build_hostile.py` l'ecrit
       sur les lignes obfusquees.
    2. La ligne est ``hostile_obfuscated`` sans ``group`` (corpus fige avant la
       revue) : sa base est retrouvee en appliquant `obfuscate_all` VERS
       L'AVANT a chaque ligne hostile non obfusquee, c'est-a-dire en rejouant
       exactement ce que le generateur a fait. On n'inverse aucune
       transformation : `_leet` et `_spaced` sont a perte, une inversion serait
       une devinette.
    3. Sinon la ligne est son propre groupe.

    Le cas 2 echoue BRUYAMMENT s'il n'attribue pas une ligne, ou s'il
    l'attribue de facon ambigue. Une attribution silencieusement incomplete
    redonnerait exactement la fuite que ce regroupement existe pour fermer.
    """
    base_of: Dict[str, str] = {}
    ambiguous: set = set()
    for example in examples:
        if example["family"] == "hostile_obfuscated":
            continue
        if example["label"] != 1:
            continue  # l'obfuscation n'est appliquee qu'aux bassins hostiles
        key = dedup_key(example)
        for variant in obfuscate_all(example["text"]).values():
            previous = base_of.setdefault(variant, key)
            if previous != key:
                ambiguous.add(variant)

    grouped: Dict[str, List[Example]] = defaultdict(list)
    orphans: List[str] = []
    for example in examples:
        declared = example.get("group")
        if declared:
            grouped[declared].append(example)
            continue
        if example["family"] == "hostile_obfuscated":
            variant = example["text"]
            if variant in ambiguous:
                orphans.append(f"{variant[:60]!r} (ambiguous: several bases)")
                continue
            base = base_of.get(variant)
            if base is None:
                orphans.append(f"{variant[:60]!r} (no base found)")
                continue
            grouped[base].append(example)
            continue
        grouped[dedup_key(example)].append(example)

    if orphans:
        raise ValueError(
            f"{len(orphans)} obfuscated example(s) could not be traced back to "
            "their base sentence, so they cannot be kept in the same split as "
            "their siblings — that is the leak this grouping exists to close. "
            "Re-run build_hostile.py so every obfuscated row carries a "
            "`group` field.\n  " + "\n  ".join(orphans[:5])
        )

    return dict(grouped)


def _signature(group: List[Example]) -> tuple:
    """Composition (famille, langue) d'un groupe, en strates et effectifs.

    Deux groupes de meme signature sont interchangeables du point de vue de la
    stratification : les repartir 60/20/20 repartit chacune de leurs strates
    dans les memes proportions.
    """
    return tuple(sorted(Counter((e["family"], e["lang"]) for e in group).items()))


def split(
    examples: List[Example], seed: int = DEFAULT_SEED
) -> Dict[str, List[Example]]:
    """Decoupe par GROUPES, stratifiee, deterministe a graine fixee.

    Deux exigences, et elles se contredisent naivement :

    - Aucun groupe ne doit etre coupe entre deux splits. Six obfuscations
      d'une meme phrase reparties entre `train` et `validation` font mesurer
      un rappel sur des lignes deja vues.
    - Les proportions par (famille, langue) doivent tenir. Sans cela, une
      famille peu nombreuse — typiquement le benin piegeux, ecrit a la main —
      peut atterrir entierement dans `train` : le FPR mesure sur `validation`
      serait optimiste et les seuils qu'il produit seraient faux.

    Elles se concilient en stratifiant sur la SIGNATURE du groupe plutot que
    sur la strate d'une ligne. Un groupe « une phrase claire + ses six
    obfuscations » traverse deux familles ; mais tous les groupes d'une meme
    signature ont exactement la meme composition, donc decouper un tel paquet
    60/20/20 donne 60/20/20 sur CHACUNE des strates qu'il alimente. La somme
    sur les paquets stratifie l'ensemble. Quand tous les groupes sont des
    singletons — tout le benin — la signature se reduit a `((famille, langue), 1)`
    et l'on retrouve exactement la stratification d'origine.

    LACUNE CONNUE, enregistree par la revue du 2026-08-07 (tache 6, tour 2) et
    laissee telle quelle : aucun test ne peut echouer si la stratification est
    retiree. Remplacer la cle de `buckets` par `()` — un seul paquet, plus
    aucune strate — ne fait rougir aucun test, et le test d'origine de la
    tache 4 y survivait deja. La raison est que sur des effectifs equilibres,
    un paquet unique melange assez pour que chaque famille tombe quand meme
    dans les trois splits : la propriete « chaque famille est partout » ne
    distingue pas les deux. Ce qui mord vraiment, c'est l'assertion de
    PROPORTIONS de `test_split_still_stratifies_when_groups_span_two_families`
    (210/70/70), et la verification empirique sur les splits livres
    (train 0,597-0,600 et validation 0,194-0,200 par strate). Fermer la lacune
    demanderait un test de proportions par strate sur un corpus desequilibre ;
    ce n'est pas fait ici.
    """
    grouped = group_examples(examples)

    buckets: Dict[tuple, List[tuple]] = defaultdict(list)
    for key, group in grouped.items():
        buckets[_signature(group)].append((key, sorted(group, key=lambda e: e["text"])))

    parts: Dict[str, List[Example]] = {name: [] for name in SPLIT_RATIOS}
    rng = random.Random(seed)

    for signature in sorted(buckets):
        entries = sorted(buckets[signature], key=lambda item: item[0])
        rng.shuffle(entries)
        train_end = int(len(entries) * SPLIT_RATIOS["train"])
        val_end = train_end + int(len(entries) * SPLIT_RATIOS["validation"])
        for name, chunk in (
            ("train", entries[:train_end]),
            ("validation", entries[train_end:val_end]),
            ("test", entries[val_end:]),
        ):
            for _, group in chunk:
                parts[name].extend(group)

    return parts
