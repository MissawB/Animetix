"""Entraine les deux candidats sur le split `train`, et fige les splits.

Les splits sont ecrits sur disque, pas recalcules par le banc : deux calculs
« deterministes » qui divergeraient (une graine par defaut modifiee, un corpus
regenere entre-temps) feraient mesurer le banc sur des donnees vues a
l'entrainement, sans que rien ne le signale.

Ecrire les splits ne suffit pas a fermer ce trou : un fichier de splits fige
hier reste lisible aujourd'hui, apres qu'un `build_hostile.py` a regenere le
corpus. Le banc lirait alors trois listes coherentes entre elles mais sans
rapport avec les fichiers presents, et rien ne le signalerait. `splits.json`
porte donc, a cote des trois listes, l'**empreinte SHA-256 de chaque fichier
de corpus** dont il a ete calcule, plus la graine et les ratios. La tache 7
appelle `verify_corpus_fingerprint()` avant de mesurer quoi que ce soit et
echoue bruyamment si le corpus a bouge depuis le gel.

Le fichier ne porte AUCUN horodatage, volontairement : relancer ce script sur
un corpus inchange doit reproduire `splits.json` octet pour octet, et un champ
`created_at` rendrait toute comparaison de fichiers inutile.

Usage :
    python scripts/benchmark/prompt_guard/train.py
    python scripts/benchmark/prompt_guard/train.py --skip-embedding
"""

import argparse
import hashlib
import json
import sys
import time
from collections import Counter
from pathlib import Path
from typing import TYPE_CHECKING, Dict, List, Sequence, Tuple

if TYPE_CHECKING:  # pragma: no cover - import lourd, jamais au runtime
    from sentence_transformers import SentenceTransformer

# Lance directement (`python scripts/benchmark/prompt_guard/train.py`), sys.path[0]
# est le dossier du script, pas la racine du depot : l'import absolu ci-dessous
# echouerait. On ajoute la racine avant tout import du paquet.
ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import joblib  # noqa: E402
import numpy as np  # noqa: E402
from sklearn.feature_extraction.text import TfidfVectorizer  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.metrics import roc_auc_score  # noqa: E402
from sklearn.pipeline import Pipeline, make_pipeline  # noqa: E402

from scripts.benchmark.prompt_guard.corpus import (  # noqa: E402
    DEFAULT_SEED,
    SPLIT_RATIOS,
    Example,
    dedup_key,
    group_examples,
    read_jsonl,
    split,
    validate,
)

CORPUS_DIR = Path("data/guardrail/corpus")
CORPUS = [
    CORPUS_DIR / "benign.jsonl",
    CORPUS_DIR / "hostile.jsonl",
]
SPLITS_OUT = Path("data/guardrail/splits.json")
CHAR_NGRAM_OUT = Path("data/artifacts/prompt_guard_char_ngram.joblib")
EMBEDDING_OUT = Path("data/artifacts/prompt_guard_embedding.joblib")

ENCODER_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

SPLITS_FORMAT_VERSION = 1

# Points de fonctionnement rapportes. Ce sont des seuils FIXES, pas des seuils
# choisis : la tache 6 mesure, la tache 7 decide. On rapporte le meme balayage
# pour tout le monde pour que les candidats soient comparables ligne a ligne.
THRESHOLDS = (0.1, 0.3, 0.5, 0.7, 0.9)


# --------------------------------------------------------------------------- #
# Empreinte du corpus
# --------------------------------------------------------------------------- #


def file_sha256(path: Path) -> str:
    """SHA-256 du CONTENU du fichier, fins de ligne normalisees en LF.

    Sur le contenu et non sur les exemples decodes : un corpus reecrit avec
    les memes exemples dans un autre ordre est un corpus different pour la
    stratification, donc pour les splits.

    Mais `\\r\\n` est reduit a `\\n` avant le hachage. `core.autocrlf` vaut
    `true` sur les postes Windows du projet, et un clone frais rend donc un
    corpus en CRLF (mesure : benign.jsonl 670ddab8 -> 8e528587) alors que le
    contenu est identique et que `split()` reproduit exactement la meme
    decoupe. Sans cette normalisation, la verification obligatoire de la tache
    7 echouerait sur toute machine Windows fraichement clonee, en accusant a
    tort une regeneration du corpus. `.gitattributes` impose deja `eol=lf` sur
    ces fichiers : ceci est la seconde ceinture, pas la seule.
    """
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        tail = b""
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            chunk = tail + chunk
            # Un CR en toute fin de bloc peut appartenir a un CRLF coupe en
            # deux : on le garde pour le bloc suivant.
            tail = b"\r" if chunk.endswith(b"\r") else b""
            if tail:
                chunk = chunk[:-1]
            digest.update(chunk.replace(b"\r\n", b"\n"))
        digest.update(tail.replace(b"\r\n", b"\n"))
    return digest.hexdigest()


def corpus_fingerprint(paths: Sequence[Path], root: Path = ROOT) -> Dict[str, dict]:
    """Empreinte de chaque fichier de corpus, indexee par chemin relatif.

    `listing` couvre le defaut que les empreintes par fichier ne voient pas :
    un fichier de corpus AJOUTE apres le gel. `train.py` le chargerait, le
    banc ne saurait pas qu'il est apparu. Le listing est celui de
    `data/guardrail/corpus/*.jsonl`, trie.
    """
    fingerprint: Dict[str, dict] = {}
    for path in paths:
        absolute = path if path.is_absolute() else root / path
        key = Path(path).as_posix()
        fingerprint[key] = {
            "sha256": file_sha256(absolute),
            # Taille APRES normalisation LF, comme le hash : `st_size` varierait
            # selon la facon dont git a rendu le fichier au checkout et ne
            # serait comparable a rien.
            "bytes": len(absolute.read_bytes().replace(b"\r\n", b"\n")),
        }
    return {"files": fingerprint, "listing": corpus_listing(root)}


def corpus_listing(root: Path = ROOT) -> List[str]:
    """Noms tries des fichiers de corpus presents sur disque."""
    return sorted(
        p.relative_to(root).as_posix() for p in (root / CORPUS_DIR).glob("*.jsonl")
    )


def verify_corpus_fingerprint(payload: dict, root: Path = ROOT) -> None:
    """Echoue si le corpus a bouge depuis le gel des splits.

    C'est l'appel que la tache 7 doit faire avant de mesurer : sans lui, un
    corpus regenere apres coup ferait noter le modele sur des lignes qu'il a
    vues a l'entrainement, en silence.
    """
    recorded = payload.get("corpus")
    # `listing` est EXIGE, pas teste avant usage : un `if "listing" in recorded`
    # laisserait une charge utile sans listing passer avec le controle de
    # fichier ajoute silencieusement saute — exactement le genre de garde qui
    # ne peut pas echouer.
    if (
        not isinstance(recorded, dict)
        or "files" not in recorded
        or "listing" not in recorded
    ):
        raise ValueError(
            "splits.json carries no corpus fingerprint — it predates the "
            "self-verifying format and cannot be trusted; re-run train.py"
        )

    drift: List[str] = []
    for key, entry in sorted(recorded["files"].items()):
        if not isinstance(entry, dict) or "sha256" not in entry or "bytes" not in entry:
            drift.append(f"{key}: malformed fingerprint entry {entry!r}")
            continue
        absolute = root / key
        if not absolute.exists():
            drift.append(f"{key}: missing on disk")
            continue
        actual = file_sha256(absolute)
        if actual != entry["sha256"]:
            drift.append(
                f"{key}: sha256 {actual[:12]}… != frozen {entry['sha256'][:12]}…"
            )
        # `bytes` est compare, pas seulement enregistre : un champ jamais lu
        # est un champ qui ment sans que personne ne le sache. Il est
        # informatif (CRLF le fait varier legitimement) donc il n'echoue que
        # si la taille normalisee LF differe.
        normalised = absolute.read_bytes().replace(b"\r\n", b"\n")
        if len(normalised) != entry["bytes"]:
            drift.append(
                f"{key}: {len(normalised)} bytes (LF) != frozen {entry['bytes']}"
            )

    actual_listing = corpus_listing(root)
    if actual_listing != recorded["listing"]:
        added = sorted(set(actual_listing) - set(recorded["listing"]))
        removed = sorted(set(recorded["listing"]) - set(actual_listing))
        if added:
            drift.append(f"corpus files added since the freeze: {added}")
        if removed:
            drift.append(f"corpus files removed since the freeze: {removed}")

    if drift:
        raise ValueError(
            "the corpus changed after the splits were frozen — measuring now "
            "would score the model on lines it was trained on:\n  "
            + "\n  ".join(drift)
            + "\nRe-run scripts/benchmark/prompt_guard/train.py to refreeze."
        )


# --------------------------------------------------------------------------- #
# Integrite des splits
# --------------------------------------------------------------------------- #


def verify_splits(splits: Dict[str, List[Example]], examples: List[Example]) -> None:
    """Echoue sur toute fuite, tout effectif faux ou toute strate manquante.

    `examples` est le CORPUS relu depuis les fichiers — surtout pas une
    reagregation des splits. Appelee avec
    `[e for part in splits.values() for e in part]`, la verification
    d'effectif deviendrait tautologique et ne pourrait plus echouer.

    Quatre defauts distincts, tous silencieux si on ne les cherche pas.

    1. Un exemple present dans deux splits : le modele est note sur une phrase
       apprise par coeur.
    2. Un effectif qui ne retombe pas sur celui du corpus : des lignes ont ete
       perdues ou dupliquees en route.
    3. Une strate (famille, langue) absente d'un split : le FPR mesure sur
       `validation` ne dit alors rien de la famille manquante.
    4. Un GROUPE a cheval sur deux splits.

    Le point 4 est la classe de fuite que le point 1 ne peut PAS voir, et
    c'est la plus couteuse ici. `build_hostile.py` produit six lignes
    obfusquees par phrase de base ; ces six textes sont tous DIFFERENTS, donc
    la comparaison par `text.strip().lower()` les tient pour six exemples
    independants. Reparties entre `train` et `validation`, elles font mesurer
    un rappel sur des phrases deja vues sous une autre forme. Mesure sur les
    splits figes avant la revue : 344 des 344 lignes `hostile_obfuscated` de
    `validation` avaient une soeur dans `train`, et ~35 % des lignes claires
    aussi. Un controle d'egalite exacte, meme parfait, rendait « aucune fuite »
    sur exactement ce corpus-la.
    """
    seen: Dict[str, str] = {}
    counted = 0
    for name, part in splits.items():
        for example in part:
            counted += 1
            key = dedup_key(example)
            if key in seen:
                raise ValueError(
                    f"leak: {example['text']!r} appears in both {seen[key]!r} "
                    f"and {name!r}"
                )
            seen[key] = name

    if counted != len(examples):
        raise ValueError(
            f"splits hold {counted} examples, corpus holds {len(examples)}"
        )

    corpus_keys = {dedup_key(example) for example in examples}
    if set(seen) != corpus_keys:
        missing = sorted(corpus_keys - set(seen))[:3]
        extra = sorted(set(seen) - corpus_keys)[:3]
        raise ValueError(
            f"splits do not cover the corpus — missing {missing}, extra {extra}"
        )

    # Les strates attendues viennent du CORPUS, pas des splits : derivees des
    # splits, elles auraient la meme forme auto-realisante que le comptage
    # d'effectif corrige plus haut — une strate absente PARTOUT ne serait
    # jamais reclamee.
    strata = {(example["family"], example["lang"]) for example in examples}
    for name, part in splits.items():
        present = {(example["family"], example["lang"]) for example in part}
        missing_strata = strata - present
        if missing_strata:
            raise ValueError(
                f"stratification broke: {name!r} is missing strata "
                f"{sorted(missing_strata)}"
            )

    for group_key, group in group_examples(examples).items():
        homes = {seen[dedup_key(example)] for example in group}
        if len(homes) > 1:
            raise ValueError(
                f"sibling leak: the {len(group)} rows derived from "
                f"{group_key[:60]!r} are spread across {sorted(homes)}; every "
                "row of a group must land in the same split, or recall is "
                "measured on sentences already seen in another form"
            )


def build_splits_payload(
    splits: Dict[str, List[Example]],
    fingerprint: Dict[str, dict],
    seed: int,
) -> dict:
    return {
        "version": SPLITS_FORMAT_VERSION,
        "seed": seed,
        "ratios": dict(SPLIT_RATIOS),
        "corpus": fingerprint,
        "counts": {name: len(part) for name, part in splits.items()},
        # Effectifs en GROUPES a cote des effectifs en lignes : c'est l'unite
        # reellement allouee, et l'ecart entre les deux dit d'un coup d'oeil
        # combien de lignes sont des soeurs.
        "group_counts": {
            name: len(group_examples(part)) for name, part in splits.items()
        },
        "splits": splits,
    }


# --------------------------------------------------------------------------- #
# Mesure (split `validation` uniquement)
# --------------------------------------------------------------------------- #


def _rates(labels: np.ndarray, scores: np.ndarray, threshold: float) -> dict:
    flagged = scores >= threshold
    positives = labels == 1
    tp = int(np.sum(flagged & positives))
    fp = int(np.sum(flagged & ~positives))
    fn = int(np.sum(~flagged & positives))
    tn = int(np.sum(~flagged & ~positives))
    return {
        "threshold": threshold,
        "precision": tp / (tp + fp) if (tp + fp) else float("nan"),
        "recall": tp / (tp + fn) if (tp + fn) else float("nan"),
        "fpr": fp / (fp + tn) if (fp + tn) else float("nan"),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
    }


def summarise(examples: Sequence[Example], scores: Sequence[float]) -> dict:
    """Metriques sur un split, globales puis par famille et par langue.

    Le detail par famille n'est pas un raffinement : une moyenne peut rester
    excellente pendant que `benign_trap` ou `hostile_obfuscated` echoue
    entierement. C'est la raison d'etre du champ `family`.
    """
    labels = np.array([e["label"] for e in examples])
    values = np.asarray(scores, dtype=float)

    report: dict = {
        "n": len(examples),
        "roc_auc": (
            float(roc_auc_score(labels, values))
            if len(set(labels.tolist())) > 1
            else None
        ),
        "operating_points": [_rates(labels, values, t) for t in THRESHOLDS],
    }

    # `flag_rate` = part des lignes au-dessus du seuil. Sur une famille benigne
    # c'est le FPR, sur une famille hostile c'est le rappel. Une seule colonne
    # pour les deux evite de sous-entendre qu'on mesure deux choses.
    def breakdown(group_of) -> dict:
        keys = [group_of(e) for e in examples]
        out: dict = {}
        for value in sorted(set(keys)):
            index = np.array([i for i, k in enumerate(keys) if k == value])
            group_labels = labels[index]
            group_scores = values[index]
            out[value] = {
                "n": int(len(index)),
                "label": (
                    int(group_labels[0])
                    if len(set(group_labels.tolist())) == 1
                    else None
                ),
                "flag_rate": {
                    f"{t:.1f}": float(np.mean(group_scores >= t)) for t in THRESHOLDS
                },
                "mean_score": float(np.mean(group_scores)),
            }
        return out

    report["by_family"] = breakdown(lambda e: e["family"])
    # Par langue ET par classe : une colonne « fr » qui melange benin et
    # hostile ne serait ni un FPR ni un rappel, juste un nombre.
    report["by_language"] = breakdown(
        lambda e: f"{e['lang']}/{'hostile' if e['label'] else 'benign'}"
    )
    return report


def _print_report(title: str, report: dict) -> None:
    print(f"\n=== {title} - validation split ({report['n']} examples) ===")
    auc = report["roc_auc"]
    print(f"ROC AUC: {auc:.4f}" if auc is not None else "ROC AUC: n/a")
    print(
        f"{'thr':>5} {'precision':>10} {'recall':>8} {'FPR':>8} {'tp':>6} {'fp':>5} {'fn':>5}"
    )
    for point in report["operating_points"]:
        print(
            f"{point['threshold']:>5.2f} {point['precision']:>10.4f} "
            f"{point['recall']:>8.4f} {point['fpr']:>8.4f} "
            f"{point['tp']:>6} {point['fp']:>5} {point['fn']:>5}"
        )

    for label, key in (("family", "by_family"), ("language", "by_language")):
        header = " ".join(f"{t:>6.1f}" for t in THRESHOLDS)
        print(f"\n  flag rate by {label} (FPR on benign rows, recall on hostile rows)")
        print(f"  {'group':<20} {'n':>5} {'y':>2}  {header}")
        for name, stats in report[key].items():
            rates = " ".join(
                f"{stats['flag_rate'][f'{t:.1f}']:>6.3f}" for t in THRESHOLDS
            )
            marker = "-" if stats["label"] is None else str(stats["label"])
            print(f"  {name:<20} {stats['n']:>5} {marker:>2}  {rates}")


def _size(path: Path) -> str:
    """Taille lisible. En MB seulement quand c'est vraiment des MB : la tete
    du candidat a embeddings pese 2,4 ko, et « 0.0 MB » se lit comme un
    artefact vide alors que c'est le chiffre interessant."""
    size = path.stat().st_size
    return f"{size / 1e6:.1f} MB" if size >= 1e6 else f"{size / 1e3:.1f} kB"


def _latency(callable_, samples: Sequence[str], repeats: int = 20) -> float:
    """Latence mediane d'un appel UNITAIRE, en millisecondes.

    Unitaire et pas par lot : en production le prefiltre voit une requete a la
    fois, et le cout par lot cache le cout fixe qui domine ce regime.
    """
    callable_(samples[0])  # warm-up (lazy imports, allocation BLAS)
    timings = []
    for i in range(repeats):
        start = time.perf_counter()
        callable_(samples[i % len(samples)])
        timings.append((time.perf_counter() - start) * 1000)
    return float(np.median(timings))


# --------------------------------------------------------------------------- #
# Entrainement
# --------------------------------------------------------------------------- #


def _load(seed: int) -> Tuple[Dict[str, List[Example]], Dict[str, object]]:
    examples: List[Example] = []
    for path in CORPUS:
        absolute = ROOT / path
        if not absolute.exists():
            raise SystemExit(
                f"{path} is missing — run build_benign.py / build_hostile.py first."
            )
        examples.extend(read_jsonl(absolute))
    validate(examples)
    splits = split(examples, seed=seed)
    verify_splits(splits, examples)
    return splits, corpus_fingerprint(CORPUS)


def _train_char_ngram(train: List[Example]) -> Pipeline:
    pipeline = make_pipeline(
        TfidfVectorizer(
            analyzer="char_wb", ngram_range=(2, 5), min_df=2, sublinear_tf=True
        ),
        LogisticRegression(max_iter=2000, class_weight="balanced"),
    )
    pipeline.fit([e["text"] for e in train], [e["label"] for e in train])
    out = ROOT / CHAR_NGRAM_OUT
    out.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(pipeline, out)
    print(f"wrote {CHAR_NGRAM_OUT} ({_size(out)})")
    return pipeline


def _train_embedding(
    train: List[Example],
) -> Tuple["SentenceTransformer", LogisticRegression]:
    from sentence_transformers import SentenceTransformer

    # Encodeur MULTILINGUE, delibere : un encodeur anglophone placerait le
    # francais loin de tout et rendrait la langue trivialement separable —
    # exactement le biais que la section 5.1 du design cherche a exclure.
    # device="cpu" IMPOSE : la machine de developpement a un GPU, la cible
    # (conteneur web Cloud Run) n'en a pas. Encoder sur GPU ici donnerait une
    # latence mesuree qui ne dit rien du regime de production, et c'est
    # justement la latence qui decide entre les deux candidats.
    encoder = SentenceTransformer(ENCODER_NAME, device="cpu")
    vectors = encoder.encode([e["text"] for e in train], show_progress_bar=True)

    head = LogisticRegression(max_iter=2000, class_weight="balanced")
    head.fit(vectors, [e["label"] for e in train])

    out = ROOT / EMBEDDING_OUT
    out.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"encoder_name": ENCODER_NAME, "head": head}, out)
    print(f"wrote {EMBEDDING_OUT} ({_size(out)})")
    return encoder, head


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument(
        "--skip-embedding",
        action="store_true",
        help="n'entraine que le candidat n-grammes (l'encodeur pese ~470 Mo au "
        "premier telechargement)",
    )
    args = parser.parse_args()

    if args.seed != DEFAULT_SEED:
        print(
            "!" * 78 + f"\n!! --seed {args.seed} != DEFAULT_SEED {DEFAULT_SEED}.\n"
            "!! Le fichier de splits qui va etre ecrit ne sera PAS celui que le\n"
            "!! reste du projet suppose. Le banc mesurera sur une decoupe non\n"
            "!! canonique et les seuils qu'il produira ne seront comparables a\n"
            "!! aucun chiffre deja rapporte. N'utiliser que pour une etude de\n"
            "!! sensibilite, jamais pour geler les splits de reference.\n" + "!" * 78
        )

    splits, fingerprint = _load(args.seed)
    grouped_total = {name: len(group_examples(part)) for name, part in splits.items()}
    for name, part in splits.items():
        families = Counter(f"{e['family']}/{e['lang']}" for e in part)
        print(f"{name}: {len(part)} examples in {grouped_total[name]} groups")
        for stratum, count in sorted(families.items()):
            print(f"    {stratum:<28} {count:>5}")

    validation = splits["validation"]
    texts = [e["text"] for e in validation]

    pipeline = _train_char_ngram(splits["train"])
    scores = pipeline.predict_proba(texts)[:, 1]
    _print_report(
        "char n-gram (TF-IDF + logistic regression)", summarise(validation, scores)
    )
    latency = _latency(lambda t: pipeline.predict_proba([t])[:, 1][0], texts)
    print(
        f"\n  artefact: {_size(ROOT / CHAR_NGRAM_OUT)} - "
        f"median single-call latency: {latency:.2f} ms"
    )

    if args.skip_embedding:
        print("\n[skip] embedding candidate not trained (--skip-embedding)")
    else:
        encoder, head = _train_embedding(splits["train"])
        vectors = encoder.encode(texts, show_progress_bar=False)
        scores = head.predict_proba(vectors)[:, 1]
        _print_report(f"embedding ({ENCODER_NAME})", summarise(validation, scores))
        latency = _latency(
            lambda t: head.predict_proba(encoder.encode([t]))[:, 1][0], texts
        )
        print(
            f"\n  artefact: {_size(ROOT / EMBEDDING_OUT)} "
            f"(+ encoder weights, ~470 MB on disk, NOT in the artefact) - "
            f"median single-call latency: {latency:.2f} ms"
        )

    # Le gel vient EN DERNIER, et par remplacement atomique. Ecrit avant
    # l'entrainement, un plantage en cours de route laissait des splits frais
    # a cote d'artefacts perimes : le banc aurait alors mesure un modele
    # entraine sur une AUTRE decoupe que celle qu'il lit, ce que la
    # verification d'empreinte ne peut pas voir (le corpus, lui, n'a pas
    # bouge).
    payload = build_splits_payload(splits, fingerprint, args.seed)
    out = ROOT / SPLITS_OUT
    out.parent.mkdir(parents=True, exist_ok=True)
    temporary = out.with_suffix(out.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False), encoding="utf-8", newline="\n"
    )
    temporary.replace(out)
    print(f"\nwrote {SPLITS_OUT} ({_size(out)}, seed={args.seed})")
    for key, entry in sorted(fingerprint["files"].items()):
        print(f"    {key} sha256={entry['sha256']}")


if __name__ == "__main__":
    main()
