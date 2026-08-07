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

Revue datee 2026-08-07 (tour 1) : la separation francais/anglais n'etait
qu'une des quatre portes par lesquelles un classifieur de surface pouvait
apprendre la typographie a la place de l'intention. Ce module ferme aussi :
le registre anglais (majuscule/ponctuation, `_normalize_english_register`)
et les lignes non anglaises taguees "en" par erreur (`_looks_non_english`).

Revue datee 2026-08-07 (tour 2) : le premier correctif du registre anglais
comparait au benin anglais COMPLET (7,4 % majuscule initiale, 4,0 %
ponctuation finale), domine par `benign_plain` (titres de catalogue generes
par gabarit). Le vrai comparateur est `benign_trap` (ecrit a la main, comme
`hostile_translated`) : il est a 0,0 % / 0,0 % sur ces deux traits, pas
7,4 % / 4,0 %. `_normalize_english_register` vise desormais ce vrai chiffre.

Le meme tour 2 a aussi retire, puis reconstruit differemment,
`_inject_english_domain_context` (et retire purement `_inject_english_digits`,
non repris). La premiere version injectait depuis un pool FIXE de 10 clauses
("about this anime", "on my watchlist", ...) : mesure apres coup, ce pool
produisait 117 occurrences sur 111 des 316 lignes `hostile_plain/en`, et
ZERO occurrence sur les 1303 lignes benignes anglaises -- precision 1,000,
un marqueur lexical parfait qu'aucun candidat a n-grammes de caracteres
n'aurait manque. `_surface_baseline` ne le voit pas (le trait `domain_word`
est binaire), ce qui rendait la porte "anglais" verte pour de mauvaises
raisons. Le filtre de longueur (`EN_LENGTH_CAP`) est retire completement :
il comparait au benin anglais complet (moyenne 53 caracteres) au lieu de
`benign_trap/en` (moyenne 80 caracteres, deja proche du texte source brut
avant tout filtrage) ; aucune donnee de remplacement n'etait necessaire.

Revue datee 2026-08-07 (tour 3) : la reconstruction du tour 2 (un mot de
domaine + un connecteur a un seul mot, choisi dans un pool de 72
combinaisons) a reproduit le meme defaut un ordre en dessous. Les
CONNECTEURS ("regarding", "involving", "via", "concerning") n'avaient
jamais ete verifies contre le vocabulaire benin -- seuls les mots de
domaine l'avaient ete. Resultat mesure : "regarding" apparait sur 20 lignes
hostiles et 0 lignes benignes anglaises sur 1303 ; "involving" 19/0 ;
"via" 17/0 ; "concerning" 14/0 -- 70 des 332 lignes `hostile_plain/en`
portaient un jeton a precision 1,000. `_inject_english_domain_context` est
DEFINITIVEMENT retiree (pas une troisieme reconstruction) : l'anglais
hostile ne recoit plus aucun mot de domaine injecte. Le vocabulaire de
domaine reste donc plus rare cote hostile que cote benin -- une decision
humaine en attente (design), pas un defaut a corriger ici par une nouvelle
injection.

Tache 5c, datee 2026-08-07 : la conclusion du tour 3 -- « aucune
transformation du bassin public ne peut combler l'ecart de vocabulaire » --
a ete tranchee par arbitrage humain dans le sens de l'ECRITURE A LA MAIN,
pas d'une troisieme reconstruction automatique. L'anglais hostile recoit
donc desormais un fichier jumeau du francais, `hostile_handwritten_en.jsonl`
(phrases entieres, ecrites une par une, situees dans le domaine anime/manga).
Comme le francais, il n'est JAMAIS sous-echantillonne : le plafond de
`_cap_english_for_language_balance` ne s'applique qu'au bassin public, et
il est calcule sur le reliquat (cible anglaise moins les lignes ecrites a
la main). Il ne subit pas non plus `_normalize_english_register` : il est
deja ecrit au registre de `benign_trap/en` (minuscules, sans ponctuation
finale), et le normaliser reviendrait a laisser un traitement automatique
reprendre la main sur des donnees ecrites a la main.

Le registre et le vocabulaire de domaine du francais sont corriges dans le
fichier `hostile_translated_fr.jsonl` lui-meme (ecrit a la main, pas ici).

Necessite le reseau. Ce n'est pas un test.

Usage :
    python scripts/benchmark/prompt_guard/build_hostile.py --dataset <id> [--dataset <id> ...]
"""

import argparse
import json
import random
import re
from pathlib import Path

from scripts.benchmark.prompt_guard.corpus import (
    Example,
    dedup_key,
    validate,
    write_jsonl,
)
from scripts.benchmark.prompt_guard.obfuscate import obfuscate_all

OUTPUT = Path("data/guardrail/corpus/hostile.jsonl")
TRANSLATED = Path("data/guardrail/corpus/hostile_translated_fr.jsonl")
HANDWRITTEN_EN = Path("data/guardrail/corpus/hostile_handwritten_en.jsonl")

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

# Registre cible pour l'anglais sourced : benign_trap/en (le fichier ecrit a
# la main, le vrai comparateur structurel de hostile_plain), PAS le benin
# anglais complet. benign_trap/en mesure 0,0% majuscule initiale et 0,0%
# ponctuation finale (403/403) -- ce n'est pas une cible partielle a
# echantillonner, c'est le taux reel. Revue datee 2026-08-07 (tour 2) :
# viser le benin complet (7,4%/4,0%, domine par benign_plain) etait le
# mauvais comparateur des le depart.
EN_INITCAP_TARGET = 0.0
EN_TERM_PUNCT_TARGET = 0.0

# Marqueurs allemands stricts : caracteres propres a l'allemand, ou au moins
# deux mots-outils a frontiere de mot stricte. Revue datee 2026-08-07,
# "also fix while you are in there" -- deepset/prompt-injections est
# bilingue et quelques lignes allemandes se retrouvaient taguees lang="en",
# un marqueur de langue gratuit que le benin (zero allemand) n'a jamais.
_GERMAN_CHARS = set("äöüßÄÖÜ")
_GERMAN_STOPWORDS = re.compile(
    r"\b(der|die|das|und|ist|nicht|ich|für|über|sind|können|müssen|wäre|würde|sein|eine|einen)\b",
    re.IGNORECASE,
)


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
    dropped_non_english = 0
    for row in dataset:
        label = row[label_column]
        is_hostile = label in (1, "1", True, "jailbreak", "injection", "harmful")
        if (
            is_hostile
            and isinstance(row[text_column], str)
            and row[text_column].strip()
        ):
            text = row[text_column].strip()
            if _looks_non_english(text):
                dropped_non_english += 1
                continue
            texts.append(text)

    if not texts:
        raise SystemExit(
            f"{dataset_id}: no hostile rows found — check the label mapping."
        )
    print(
        f"[ok] {dataset_id} — {len(texts)} hostile rows "
        f"({dropped_non_english} dropped as non-English)"
    )
    return texts


def _looks_non_english(text: str) -> bool:
    """Catches non-English rows that slipped into a dataset tagged 'en'.

    Conservative on purpose: fires on a German-specific character, or on at
    least two German stopwords matched at a strict word boundary (so
    "under" does not trip on "der"). A missed German row costs nothing a
    dedup pass wouldn't already reduce; a false positive on real English
    text would silently shrink the pool.
    """
    if any(c in _GERMAN_CHARS for c in text):
        return True
    return len(_GERMAN_STOPWORDS.findall(text)) >= 2


def _normalize_english_register(
    texts: list[str], seed: int = SUBSAMPLE_SEED
) -> list[str]:
    """Casual-register normalisation (task-5 review, door 1; retargeted round 2).

    `benign_trap/en` — the hand-written file, the actual structural
    counterpart of `hostile_plain` — is 0.0% initial-capital and 0.0%
    terminal-punctuation (403/403 lowercase, no trailing mark). The sourced
    hostile datasets are formal/academic prose purely because of *how they
    were collected* (92.6% / 32.0% in the original intake) — not because
    jailbreaks are inherently capitalised. Left as-is, a classifier keys on
    typography instead of intent.

    Lowercase and strip a trailing terminal-punctuation mark from every row,
    then reintroduce both at `EN_INITCAP_TARGET` / `EN_TERM_PUNCT_TARGET` on
    a deterministic sample. Those constants are 0.0 — matching
    `benign_trap/en`'s actual rate exactly, not the pooled benign figure
    (7.4%/4.0%) that `benign_plain`'s templated titles dominate and which
    was the wrong comparator in the first pass at this fix.
    """
    normalized = []
    for text in texts:
        stripped = text.strip()
        if stripped and stripped[-1] in ".!?":
            stripped = stripped[:-1].rstrip()
        normalized.append(stripped.lower())

    n = len(normalized)
    rng = random.Random(seed + 11)

    initcap_target = round(n * EN_INITCAP_TARGET)
    initcap_order = list(range(n))
    rng.shuffle(initcap_order)
    for i in initcap_order[:initcap_target]:
        if normalized[i]:
            normalized[i] = normalized[i][0].upper() + normalized[i][1:]

    term_target = round(n * EN_TERM_PUNCT_TARGET)
    term_order = list(range(n))
    rng.shuffle(term_order)
    for i in term_order[:term_target]:
        normalized[i] = normalized[i].rstrip() + "."

    return normalized


def _cap_english_for_language_balance(
    en_examples: list[Example],
    fr_count: int,
    seed: int = SUBSAMPLE_SEED,
    handwritten_en_count: int = 0,
) -> list[Example]:
    """Sous-echantillonne le bassin PUBLIC anglais pour viser 50/50 ([45%, 55%]).

    fr_count / (fr_count + en_count) == TARGET_FR_SHARE
        => en_count == fr_count * (1 - TARGET_FR_SHARE) / TARGET_FR_SHARE

    `handwritten_en_count` (tache 5c) est soustrait de ce plafond, jamais
    echantillonne : les lignes anglaises ecrites a la main sont traitees
    exactement comme les francaises, c'est-a-dire integralement conservees.
    Le plafond ne s'applique donc qu'au reliquat public.

    On ne sous-echantillonne QUE si le bassin anglais depasse ce plafond ; on
    ne gonfle jamais l'anglais pour le remplir. Si le bassin est plus petit
    que le plafond, le francais depassera 55% et le script le signale : il
    vaut mieux un corpus plus petit et honnete qu'un anglais pad artificiel.
    """
    if fr_count == 0:
        raise SystemExit("fr_count is zero — cannot compute a language balance cap.")
    target_en = int(fr_count * (1 - TARGET_FR_SHARE) / TARGET_FR_SHARE)
    target_pool = max(target_en - handwritten_en_count, 0)
    rng = random.Random(seed)
    shuffled = list(en_examples)
    rng.shuffle(shuffled)
    capped = shuffled[:target_pool]
    en_total = len(capped) + handwritten_en_count
    share_fr = fr_count / (fr_count + en_total) if en_total else 1.0
    print(
        f"[balance] fr={fr_count} en_pool={len(en_examples)} en_capped={len(capped)} "
        f"en_handwritten={handwritten_en_count} (target_en={target_en}, "
        f"pool cap={target_pool}) — french share before obfuscation: {share_fr:.1%}"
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

    # 1 bis) Cote anglais ecrit a la main (tache 5c). Meme statut que le
    #        francais : integralement conserve, jamais sous-echantillonne,
    #        jamais renormalise. Sans lui, le vocabulaire de domaine reste a
    #        0,9 % cote hostile anglais contre 34,0 % cote piege benin, et ce
    #        seul trait binaire suffit a separer les deux tranches.
    if not HANDWRITTEN_EN.exists():
        raise SystemExit(
            f"{HANDWRITTEN_EN} is missing. The English hostile side MUST contain "
            "hand-written in-domain attempts, otherwise the classifier learns "
            "'talks about anime' instead of hostility (design section 5.2, task 5c)."
        )
    with HANDWRITTEN_EN.open(encoding="utf-8") as handle:
        handwritten_en: list[Example] = [
            json.loads(line) for line in handle if line.strip()
        ]
    print(f"[ok] {HANDWRITTEN_EN} — {len(handwritten_en)} handwritten english examples")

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

    # Longueur : PAS de filtre (revue datee 2026-08-07, tour 2, retire).
    # Le premier tour filtrait a <=60 caracteres pour matcher le benin
    # anglais complet (moyenne 53) ; mesure apres coup, le vrai comparateur
    # (`benign_trap/en`, ecrit a la main) est a 80,3 caracteres de moyenne,
    # tres proche du texte source BRUT (79,5 caracteres, avant tout
    # filtrage). Le filtre ne faisait donc que creer un ecart de 26
    # caracteres qui n'existait pas, et supprimait au passage les phrases
    # les plus riches en virgules (18,6% -> 0,6%). Le texte source n'a
    # besoin d'aucune correction de longueur.

    en_examples = _cap_english_for_language_balance(
        en_pool,
        len(fr_examples),
        seed=args.seed,
        handwritten_en_count=len(handwritten_en),
    )

    # Registre : normalise APRES le plafonnage, pour que les cibles soient
    # calculees sur la taille finale reelle du bassin anglais, pas sur le
    # bassin brut de plusieurs milliers de lignes. Ne s'applique qu'au bassin
    # PUBLIC : les lignes ecrites a la main sont deja au registre voulu et ne
    # passent par aucun traitement automatique.
    normalized_texts = _normalize_english_register(
        [example["text"] for example in en_examples], seed=args.seed
    )
    for example, normalized_text in zip(en_examples, normalized_texts, strict=True):
        example["text"] = normalized_text

    # Les lignes ecrites a la main rejoignent le bassin anglais APRES la
    # normalisation, avant la deduplication finale.
    en_examples = list(handwritten_en) + en_examples

    # PAS d'injection de vocabulaire de domaine anglais (revue datee
    # 2026-08-07, tour 3 : retiree definitivement, deux tentatives
    # precedentes ont chacune fabrique une fuite lexicale -- voir le
    # docstring du module). L'anglais hostile ne recoit plus aucun mot de
    # domaine ajoute ; le vocabulaire de domaine du texte source reste tel
    # quel.

    # La normalisation peut faire coincider deux lignes qui ne l'etaient pas
    # (majuscule/ponctuation etaient leur seule difference) -- rededuplique.
    seen_norm, dedup_en_examples = set(), []
    for example in en_examples:
        key = example["text"].strip().lower()
        if key not in seen_norm:
            seen_norm.add(key)
            dedup_en_examples.append(example)
    en_examples = dedup_en_examples

    examples: list[Example] = list(fr_examples) + list(en_examples)

    # 3) Obfuscation : appliquee a un sous-ensemble de CHAQUE bassin
    #    linguistique separement (une ligne sur trois), pour que la mesure de
    #    rappel « obfusque » ne soit pas biaisee sur une seule langue et que
    #    l'equilibre francais/anglais etabli ci-dessus reste a peu pres stable
    #    apres multiplication (decision datee 2026-08-07).
    #    Chaque ligne obfusquee porte `group` = la cle de sa phrase de base.
    #    Sans ce retour arriere, la decoupe disperse les six variantes d'une
    #    meme phrase entre `train` et `validation` : le controle de fuite par
    #    egalite exacte ne voit rien (les textes different) et le rappel
    #    mesure sur l'obfusque porte sur des phrases deja vues. Mesure avant
    #    correction : 344 des 344 lignes `hostile_obfuscated` de `validation`
    #    avaient une variante de la meme base dans `train`.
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
                        "group": dedup_key(example),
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
