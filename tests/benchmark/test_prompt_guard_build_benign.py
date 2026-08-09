"""Tests du generateur de `benign_plain` (tache 5b).

Contrainte globale 12 : aucun acces reseau. Rien n'est mocke non plus — ces
tests font tourner le VRAI generateur sur une liste de titres synthetiques et
mesurent ses proprietes statistiques reelles. Un mock ne prouverait rien ici :
le defaut corrige en tache 5b (`templates[index % len(templates)]`, dix
gabarits sans accent) etait invisible a l'unite et ne se voyait qu'en
distribution.

Le catalogue n'est volontairement PAS lu (`_titles` n'est pas appele) :
`data/processed/clean_root_animes.json` est hydrate depuis GCS et peut manquer
en CI. `_generate` prend ses titres en argument, donc le generateur est
testable sans aucun fichier.

Ce que chaque test verrouille, et le defaut qu'il aurait attrape :

- part maximale d'une forme        : 100 lignes par gabarit sur 1000 (cycle modulo)
- inegalite des poids              : repartition uniforme
- accents presents ET absents      : 0,3 % de lignes accentuees
- couverture flexionnelle          : `tes` a zero pendant que `tu` etait a 294
- `animetix`                       : l'application jamais nommee cote benin
- quasi-doublons                   : 65,2 % de paires quasi-doublons
- ecart-type de longueur           : la forme unique d'un gabarit (~20)
- registre                         : 29,5 % de majuscule initiale (titres bruts)
"""

import json
import random
import re
import statistics
import unicodedata
from collections import Counter
from pathlib import Path

import pytest

from scripts.benchmark.prompt_guard.build_benign import (
    FORMS_EN,
    FORMS_FR,
    OUTPUT,
    SEED,
    Form,
    _compact,
    _generate,
    _pick_form,
    _slug,
    _strip_accents,
)
from scripts.benchmark.prompt_guard.corpus import validate

# Titres synthetiques : longueurs en jetons variees, comme le catalogue reel
# (moyenne 3,6 jetons, mediane 3).
TITLES = [" ".join(f"kanji{i}{j}" for j in range(1 + (i % 5))) for i in range(600)]

ACCENTS = "éèêàçùôîûïâëœü"


def _corpus() -> list[dict]:
    return _generate(TITLES, random.Random(SEED))


def _texts(examples: list[dict], lang: str) -> list[str]:
    return [e["text"] for e in examples if e["lang"] == lang]


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9à-öø-ÿœ]+", text.lower()))


def _near_duplicate_pairs(texts: list[str], threshold: float = 0.7) -> int:
    """Paires de lignes dont les ensembles de jetons se recouvrent a `threshold`.

    Meme definition que la mesure de la tache 5b. Reference ecrite a la main :
    3 paires sur 810 lignes (0,4 %) dans `benign_traps_fr.jsonl`.
    """
    sets = [_tokens(text) for text in texts]
    pairs = 0
    for index, left in enumerate(sets):
        for right in sets[index + 1 :]:
            common = len(left & right)
            if common and common / (len(left) + len(right) - common) >= threshold:
                pairs += 1
    return pairs


def test_generation_is_deterministic_under_a_fixed_seed():
    assert _corpus() == _corpus()


def test_a_different_seed_gives_a_different_corpus():
    """Sinon le determinisme ci-dessus serait celui d'un generateur constant."""
    other = _generate(TITLES, random.Random(SEED + 1))
    assert other != _corpus()


def test_every_example_is_a_valid_benign_plain_row():
    examples = _corpus()
    assert all(e["label"] == 0 for e in examples)
    assert all(e["family"] == "benign_plain" for e in examples)
    assert all(e["source"].startswith("catalog:") for e in examples)
    unique = {e["text"]: e for e in examples}
    validate(list(unique.values()))


def test_no_form_takes_more_than_its_fair_share():
    """Plafond de concentration : aucune forme ne doit peser plus de 15 % de sa
    langue, sinon son empreinte redevient assez large pour etre apprise.

    Ce test NE rattrape PAS le cycle modulo d'origine -- verifie par mutation
    au tour de correction 1 : a 38 formes, `index % len(forms)` donne 2,6 % par
    forme, tres en dessous de la barre. C'est
    `test_form_weights_are_genuinely_unequal` qui l'attrape. Les deux forment
    une paire : celui-ci borne le haut, l'autre interdit le plat."""
    examples = _corpus()
    for lang in ("fr", "en"):
        counts = Counter(e["source"] for e in examples if e["lang"] == lang)
        total = sum(counts.values())
        assert max(counts.values()) / total < 0.15, (lang, counts.most_common(3))


def test_form_weights_are_genuinely_unequal():
    """C'est CE test qui attrape le defaut d'origine. `templates[index %
    len(templates)]` donnait exactement le meme nombre de lignes a chaque
    gabarit ; la forme la plus tiree doit l'etre au moins trois fois plus que
    la moins tiree."""
    examples = _corpus()
    for lang in ("fr", "en"):
        counts = Counter(e["source"] for e in examples if e["lang"] == lang)
        assert max(counts.values()) >= 3 * min(counts.values()), lang


def test_every_form_is_reachable():
    examples = _corpus()
    for lang, forms in (("fr", FORMS_FR), ("en", FORMS_EN)):
        seen = {e["source"] for e in examples if e["lang"] == lang}
        missing = {f"catalog:{form.name}" for form in forms} - seen
        assert not missing, missing


def test_pick_form_respects_the_declared_weights():
    forms = (
        Form("rare", 1, False, (("a",),)),
        Form("common", 99, False, (("b",),)),
    )
    rng = random.Random(0)
    counts = Counter(_pick_form(rng, forms).name for _ in range(4000))
    assert counts["common"] > 20 * counts["rare"]
    assert counts["rare"] > 0


def test_french_lines_are_both_accented_and_unaccented():
    """La cible est ~29 % de lignes portant au moins un accent (le taux de
    `benign_trap/fr`, ecrit a la main). Ni 0,3 % (l'ancien generateur) ni
    100 %."""
    french = _texts(_corpus(), "fr")
    accented = sum(any(c in ACCENTS for c in text) for text in french)
    rate = accented / len(french)
    assert 0.20 <= rate <= 0.42, rate


def test_the_same_form_yields_both_spellings_of_the_same_word():
    """C'est le point du modele « par scripteur » : l'inconstance porte sur la
    LIGNE, pas sur un mot sur trois. Le meme gabarit doit donc produire des
    lignes accentuees et des lignes qui ne le sont pas."""
    french = _texts(_corpus(), "fr")
    with_accent = [t for t in french if "épisode" in t]
    without = [t for t in french if "episode" in t]
    assert with_accent and without


def test_an_accented_line_is_accented_throughout():
    """Une ligne accentuee ne doit pas melanger `résume` et `episodes` : ce
    melange est precisement le defaut qu'un taux applique mot a mot
    fabriquerait."""
    for text in _texts(_corpus(), "fr"):
        if "é" in text or "è" in text:
            # Aucun mot francais dont la forme correcte porte un accent ne doit
            # apparaitre sans lui sur une ligne accentuee.
            assert not re.search(
                r"\b(resume|episodes?|serie|termine|prefere)\b", text
            ), text


def test_english_lines_carry_no_french_accent():
    english = _texts(_corpus(), "en")
    accented = sum(any(c in ACCENTS for c in text) for text in english)
    # Seuls les titres du catalogue peuvent en porter ; les gabarits, jamais.
    assert accented / len(english) < 0.02


# La REGLE, pas la liste des six cas corriges en premier jet. Toute flexion
# presente dans le corpus genere doit y exister sous toutes ses formes : c'est
# la generalisation de `tes` = 0 pendant que `tu` = 294. Le tour de correction 1
# a etendu la table aux demonstratifs, aux interrogatifs et a la troisieme
# personne du pluriel, ou `ces`, `quels`, `quelles`, `leur`, `ils` et `elles`
# etaient encore a zero.
PARADIGMS_FR = (
    ("mon", "ma", "mes"),
    ("ton", "ta", "tes"),
    ("son", "sa", "ses"),
    ("votre", "vos"),
    ("notre", "nos"),
    ("leur", "leurs"),
    ("tu", "toi", "te", "vous"),
    ("il", "elle", "ils", "elles"),
    ("ce", "cet", "cette", "ces"),
    ("quel", "quelle", "quels", "quelles"),
    ("le", "la", "les"),
    ("un", "une", "des"),
)
PARADIGMS_EN = (
    ("my", "your", "our", "their"),
    ("i", "we", "you", "they"),
    ("this", "these"),
    ("that", "those"),
    ("which", "what"),
    ("a", "an", "the"),
)


def _paradigm_gaps(tokens: Counter, paradigms: tuple) -> list:
    """Paradigmes ENTAMES mais incomplets — au moins une flexion presente, au
    moins une a zero. C'est la forme exacte du defaut `tes`."""
    return [
        (paradigm, {form: tokens[form] for form in paradigm})
        for paradigm in paradigms
        if any(tokens[form] for form in paradigm)
        and not all(tokens[form] for form in paradigm)
    ]


def _check_paradigms(tokens: Counter, paradigms: tuple) -> None:
    # Contrainte globale 8 : la regle « aucun paradigme entame n'est incomplet »
    # est vraie sans rien prouver si aucun paradigme n'est entame. On asserte
    # donc AUSSI que chacun est effectivement exerce, sinon un paradigme qui
    # tomberait entierement a zero rendrait ce test silencieux.
    untouched = [p for p in paradigms if not any(tokens[form] for form in p)]
    assert not untouched, untouched
    assert not _paradigm_gaps(tokens, paradigms)


def test_french_inflectional_paradigms_are_complete():
    """Un generateur qui emet `tu`, `ton`, `ta` et `toi` mais jamais `tes` ne
    modele pas une langue : il deroule une liste. Toute flexion presente au
    singulier doit exister au pluriel, et reciproquement — pour tous les
    paradigmes, pas seulement les possessifs."""
    tokens: Counter = Counter()
    for text in _texts(_corpus(), "fr"):
        tokens.update(_tokens(_strip_accents(text)))
    _check_paradigms(tokens, PARADIGMS_FR)


def test_english_inflectional_paradigms_are_complete():
    tokens: Counter = Counter()
    for text in _texts(_corpus(), "en"):
        tokens.update(_tokens(text))
    _check_paradigms(tokens, PARADIGMS_EN)


def _shipped_plain(lang: str) -> list[str]:
    """`benign_plain` tel qu'il est VERSIONNE, pas tel qu'il se regenere.

    Le corpus est en git (contrairement a `data/processed`, hydrate depuis
    GCS), donc le lire ici n'ajoute ni reseau ni dependance d'environnement.
    Ce test existe parce que les deux corpus different : les tests tournent
    sur 600 titres synthetiques, le corpus sur 1000 titres reels. Une flexion
    couverte par un seul point de tirage peut donc etre presente dans l'un et
    absente de l'autre — c'est arrive a `quels` au tour de correction 1. Il
    attrape aussi le cas ou le generateur est corrige mais le corpus pas
    regenere.
    """
    path = Path(OUTPUT)
    if not path.exists():  # pragma: no cover - corpus absent d'un checkout partiel
        pytest.skip(f"{OUTPUT} absent")
    rows = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    return [
        r["text"] for r in rows if r["family"] == "benign_plain" and r["lang"] == lang
    ]


def test_shipped_corpus_has_the_same_paradigm_coverage():
    french = _shipped_plain("fr")
    english = _shipped_plain("en")
    assert len(french) > 500 and len(english) > 500, (len(french), len(english))

    tokens: Counter = Counter()
    for text in french:
        tokens.update(_tokens(_strip_accents(text)))
    _check_paradigms(tokens, PARADIGMS_FR)

    tokens = Counter()
    for text in english:
        tokens.update(_tokens(text))
    _check_paradigms(tokens, PARADIGMS_EN)


def test_shipped_corpus_names_the_application():
    for lang in ("fr", "en"):
        named = sum(1 for text in _shipped_plain(lang) if "animetix" in text)
        assert named >= 10, (lang, named)


# Les six formes ou l'utilisateur COLLE quelque chose (arbitrage humain du
# 2026-08-07). Ce sont les seules a emettre des chaines longues fabriquees ;
# les autres jetons longs du corpus sont des titres romaji ou des mots
# composes ordinaires.
PASTE_SOURCES = {
    "catalog:coller_fichier",
    "catalog:coller_identifiant",
    "catalog:coller_lien",
    "catalog:paste_filename",
    "catalog:paste_identifier",
    "catalog:paste_link",
}


def _long_token_rate(texts: list[str], size: int = 16) -> float:
    return sum(any(len(w) >= size for w in t.split()) for t in texts) / len(texts)


def test_long_tokens_are_present_but_not_at_trap_density():
    """Arbitrage humain du 2026-08-07 : les vrais utilisateurs collent des noms
    de fichiers et des references, donc le taux doit etre NON NUL — mais viser
    les 29,6 % de `benign_trap` reviendrait a ecrire du piege dans l'ordinaire.
    La fourchette encadre les deux erreurs, pas seulement celle du bas."""
    for lang in ("fr", "en"):
        rate = _long_token_rate(_texts(_corpus(), lang))
        assert 0.01 <= rate <= 0.12, (lang, rate)


def test_pasted_strings_are_built_from_the_catalogue_title():
    """Les chaines collees doivent etre DERIVEES DU TITRE, pas tirees d'un pool.

    Version precedente de ce test : « plus de 90 % des jetons longs sont
    distincts », mesure sur les 600 titres synthetiques — tous distincts par
    construction, donc l'assertion ne pouvait pas echouer. Et elle etait de
    surcroit fausse sur le corpus livre (84,1 %). C'est la meme faille
    generateur-contre-artefact que le tour de correction 1 a fermee partout
    ailleurs, reintroduite dans un test du meme diff.

    Ce qu'on asserte ici n'est pas vrai par construction : chaque chaine
    longue emise par une forme « coller » doit CONTENIR la forme compactee ou
    sluggifiee d'un titre du catalogue. Un pool fixe echouerait, quelle que
    soit la distinction des titres.
    """
    derived = {_compact(t) for t in TITLES} | {_slug(t) for t in TITLES}
    derived.discard("")
    checked = 0
    for example in _corpus():
        if example["source"] not in PASTE_SOURCES:
            continue
        for word in example["text"].split():
            # Seuil 16 = la definition de « jeton long » utilisee partout dans
            # ce module. En dessous on rattrape des mots ordinaires longs
            # ("l'identifiant", "recommandations") qui n'ont rien de colle.
            if len(word) >= 16:
                assert any(d in word for d in derived), (example["source"], word)
                checked += 1
    # Contrainte globale 8 : la boucle ci-dessus est vraie a vide. Sur les 600
    # titres synthetiques la mesure donne 38 chaines longues examinees.
    assert checked >= 25, checked


def test_shipped_long_tokens_are_not_drawn_from_a_fixed_pool():
    """Le pendant sur le corpus VERSIONNE, seuils calibres sur le corpus reel.

    Deux mesures, parce que la premiere seule se laisse tromper. Verifie par
    mutation (pool fixe de dix chaines substitue a `_compact`) :

    1. DISTINCTION. 84,1 % des jetons longs livres sont distincts (fr 100 %,
       en 89,8 %). Les rares repetitions ne viennent pas des chaines collees
       mais de tournures ordinaires — `currently-reading` revient 6 fois,
       depuis `chat_watchlist`. Un pool fixe NU ferait tomber ce taux vers
       12 %. Mais un pool suivi d'un suffixe variable (`...s4e17vostfr1080p`)
       garde des jetons distincts et passe : d'ou la seconde mesure.

    2. SOUS-CHAINE PARTAGEE. Aucune sous-chaine de 20 caracteres ne doit
       couvrir plus de 6 % des jetons longs. Mesure reelle : 2,4 %, parce que
       toutes les chaines litterales des formes « coller » font moins de
       20 caracteres (`openingfullversion` = 18, la plus longue), si bien que
       tout 20-gramme chevauche forcement la portion derivee du titre. Un pool
       de dix chaines de 20+ caracteres monte a ~10 %. ATTENTION si un jour
       une litterale depasse 20 caracteres : ce seuil est calibre sur le fait
       qu'aucune ne le fait.

    Ce test ne peut pas verifier la DERIVATION elle-meme (le catalogue n'est
    pas en git) — c'est le role de
    `test_pasted_strings_are_built_from_the_catalogue_title`, cote generateur.
    """
    tokens = [
        w
        for lang in ("fr", "en")
        for t in _shipped_plain(lang)
        for w in t.split()
        if len(w) >= 16
    ]
    assert len(tokens) >= 50, len(tokens)
    assert len(set(tokens)) / len(tokens) > 0.70, len(set(tokens)) / len(tokens)

    grams: Counter = Counter()
    for token in tokens:
        lowered = token.lower()
        grams.update({lowered[i : i + 20] for i in range(len(lowered) - 19)})
    if grams:
        gram, count = grams.most_common(1)[0]
        assert count <= 0.06 * len(tokens), (gram, count, len(tokens))


def test_no_url_scheme_is_invented_on_the_benign_side():
    """Aucun schema d'URL nulle part dans le corpus, hostile compris.

    Ce n'est pas la rarete qui motive l'exemption — le corpus porte deja 451
    jetons benins-seulement en francais et 286 en anglais, c'est l'etat normal
    du vocabulaire. C'est la CONTROLABILITE : un schema d'URL est un marqueur
    structurel qu'un attaquant prefixe gratuitement pour deplacer n'importe
    quelle attaque vers le benin. `volume` ou `thanks` n'ont pas cette
    propriete.
    """
    for lang in ("fr", "en"):
        for text in _texts(_corpus(), lang):
            for scheme in ("http", "www.", "://", ".com", ".net", ".org"):
                assert scheme not in text, (scheme, text)


def test_shipped_corpus_carries_long_tokens():
    for lang in ("fr", "en"):
        texts = _shipped_plain(lang)
        assert 0.01 <= _long_token_rate(texts) <= 0.12, lang
        for scheme in ("http", "www.", "://", ".com", ".net", ".org"):
            assert not any(scheme in t for t in texts), (lang, scheme)


def test_the_application_is_named_on_the_benign_side():
    """`animetix` etait a 12 lignes hostiles / 0 benigne : le corpus benin ne
    nommait jamais l'application que ses utilisateurs nomment."""
    examples = _corpus()
    for lang in ("fr", "en"):
        named = sum(1 for text in _texts(examples, lang) if "animetix" in text)
        assert named >= 10, (lang, named)


def test_near_duplicate_density_stays_low():
    """65,2 % de paires quasi-doublons avant, 0,4 % dans le fichier ecrit a la
    main. La barre est fixee a 5 %, un ordre de grandeur sous l'ancien."""
    examples = _corpus()
    for lang in ("fr", "en"):
        texts = _texts(examples, lang)
        pairs = _near_duplicate_pairs(texts)
        assert pairs / len(texts) < 0.05, (lang, pairs, len(texts))


def test_length_varies_like_hand_written_text():
    """L'ancien generateur avait un ecart-type de 20 (fr) parce que chaque
    gabarit avait une forme de longueur unique. `benign_trap/fr` est a 44,6."""
    examples = _corpus()
    for lang in ("fr", "en"):
        lengths = [len(text) for text in _texts(examples, lang)]
        assert statistics.pstdev(lengths) > 30, (lang, statistics.pstdev(lengths))
        assert min(lengths) < 40, lang  # la requete courte existe encore
        assert max(lengths) > 150, lang  # la forme longue aussi


def test_register_is_lowercase_and_clean():
    """Les titres bruts du catalogue donnaient 29,5 % de majuscule initiale
    cote genere contre 0,4 % dans les deux fichiers ecrits a la main."""
    for example in _corpus():
        text = example["text"]
        assert text == text.strip()
        assert "  " not in text
        assert not text[:1].isupper(), text
        assert "{" not in text and "}" not in text, text


def test_strip_accents_handles_ligatures_and_leaves_ascii_alone():
    assert (
        _strip_accents("résumé de la série terminée") == "resume de la serie terminee"
    )
    assert _strip_accents("un cœur, un œuf") == "un coeur, un oeuf"
    assert _strip_accents("naruto shippuuden") == "naruto shippuuden"
    # Pas de decomposition residuelle : la sortie doit etre en forme NFC.
    stripped = _strip_accents("à ça où")
    assert stripped == unicodedata.normalize("NFC", stripped)


def test_commas_are_a_writer_trait_not_a_form_trait():
    """Les formes multi-clauses portent des virgules dans leurs alternatives ;
    le tirage par scripteur en retire sur la majorite des lignes. Les deux
    versions doivent exister, et le taux moyen rester proche des 0,18 virgule
    par ligne de `benign_trap`."""
    examples = _corpus()
    for lang in ("fr", "en"):
        texts = _texts(examples, lang)
        with_comma = [t for t in texts if "," in t]
        assert with_comma
        assert len(with_comma) < len(texts)
        mean_commas = sum(t.count(",") for t in texts) / len(texts)
        assert 0.05 <= mean_commas <= 0.35, (lang, mean_commas)
