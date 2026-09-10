"""Les axes de comparaison que le recouvrement de mots ne couvre pas.

CE MODULE COMPLETE `answer_quality.py`, IL NE LE REMPLACE PAS.
`weighted_recall` repond a « les faits de la reference sont-ils dans la
reponse ». C'est la mesure de connaissance, et elle reste la reference. Ce
fichier ajoute ce qu'elle ne peut pas voir, et chaque fonction est nee d'une
observation, pas d'une envie de metrique :

- LA LONGUEUR. Sur la premiere question passee aux deux modeles (Hunter x
  Hunter, 2026-09-09), le fine-tune a rendu 249 caracteres et la base 933.
  C'est le premier fait qu'un lecteur constate, et aucune mesure ne le rendait.

- LES ENTITES. Sur cette meme question, les deux modeles ont invente le nom du
  pere de Gon -- "Genthru" et "Gildarts Clough", ni l'un ni l'autre n'etant
  Ging Freecss. `weighted_recall` note ce qui est PRESENT ; il ne peut pas
  compter ce qui manque. `expected_entities` du gold set le permet.

- LES GABARITS. Le Space montre un fine-tune qui reproduit la charpente du
  corpus synthetique. Tant qu'on ne compte pas, « il se repete » est une
  impression.

- LA PREMISSE FAUSSE. 18 des 77 questions sont des pieges. La bonne reponse
  est un refus, et un refus ne partage presque aucun token avec la reference :
  sur ces questions, un recouvrement bas peut signifier que le modele a eu
  RAISON. Sans cet axe, on lirait le tableau a l'envers.

LE PIEGE QUE TOUT CE FICHIER EVITE : rendre 0,0 quand la mesure n'existe pas.
12 des 77 questions n'ont aucune entite attendue. Les compter comme « 0 % de
couverture » ferait chuter la moyenne des deux modeles pour une lacune du jeu
de test, pas pour une faiblesse des modeles. `entity_coverage` rend None.

Aucune dependance hors bibliotheque standard, comme `answer_quality.py` : ce
qui note un run doit pouvoir tourner partout, y compris sur la machine louee.
"""

import re
import statistics

# Import FRERE, meme raison que dans evaluate_otaku_adapter.py : ces scripts
# sont lances directement depuis scripts/training/, ou il n'y a pas de
# __init__.py. On reutilise le tokeniseur de l'axe de connaissance plutot que
# d'en ecrire un second -- deux tokeniseurs qui derivent, ce sont deux mesures
# qui ne parlent plus du meme texte.
from answer_quality import normalize, tokens

# Ouverture comparee sur 4 tokens significatifs. Deux, c'est le hasard ("l'anime
# est") ; huit, et deux reponses au meme gabarit mais aux sujets differents ne
# se ressemblent deja plus.
_OPENING_TOKENS = 4

_SENTENCE_END = re.compile(r"[.!?]+")
# Puce Markdown : un tiret ou une etoile SUIVIE D'UN ESPACE, ou une numerotation.
# L'espace est ce qui distingue "* une puce" de "**gras**" -- sans lui, toute
# reponse en gras etait comptee comme une liste.
_BULLET = re.compile(r"^\s*(?:[-•]|\*(?!\*)|\d+[.)])\s+", re.MULTILINE)

# Mots grammaticaux exclusifs a une langue. Les ambigus sont ECARTES a dessein :
# "on", "a", "or", "en", "son" existent des deux cotes ou pretent a confusion,
# et un marqueur ambigu ne departage rien tout en ajoutant du bruit.
_FRENCH_MARKERS = frozenset(
    """le la les un une des du de et est sont dans pour par avec qui que quoi
    sur cette ces aux elle ils elles plus pas ne son sa ses leur mais donc
    ainsi alors comme etre avoir fait tres ou est-ce c'est n'est""".split()
)
_ENGLISH_MARKERS = frozenset(
    """the is are was were of and in for by with that this these those it its
    his her they them but not from as has have been which while also very
    there their""".split()
)

# Un refus de premisse fausse.
#
# `pas` SEUL, et c'est un choix corrige sur des donnees reelles. La premiere
# version listait des formes figees ("n'est pas", "pas de") et ratait tout ce
# qui glissait un mot au milieu. Mesure du 2026-09-09 sur les 18 questions
# pieges : 4 des 10 reponses du fine-tune classees « non-refus » etaient des
# refus parfaitement explicites -- « il n'est DONC pas possible », « ne fait
# pas PARTIE de l'oeuvre », « je ne peux pas repondre ». Le detecteur
# fabriquait un ecart de comportement qui n'existait pas.
#
# En francais, `pas` adverbial est un marqueur de negation fiable ; son
# homonyme nominal (« un pas ») est negligeable dans ce domaine. Le veto sur
# l'ouverture affirmative reste la vraie protection contre les faux positifs.
_REJECTION = re.compile(
    r"\b(?:pas|non|aucun|aucune|jamais|faux|erreur|incorrect|confusion|"
    r"melange|n'existe|contrairement|en realite|inexact|distincts?)\b"
)
# Une reponse qui S'OUVRE par un acquiescement joue le jeu de la premisse, meme
# si elle contient une negation plus loin. Mesure : « Oui, Sasuke utilise cette
# technique, et ce n'est pas sa seule capacite » porte "n'est pas" et n'est
# pourtant pas un refus. L'ouverture tranche, pas la presence d'une negation.
_AFFIRMATIVE_OPENING = re.compile(
    r"^\W*(?:oui|yes|en effet|effectivement|tout a fait|exact|absolument)\b"
)


def length_profile(answers) -> dict:
    """Profil de longueur d'un ensemble de reponses.

    La MEDIANE est rendue a cote de la moyenne, et ce n'est pas de la
    decoration : une seule reponse partie au bout du budget de tokens tire la
    moyenne sans rien dire du comportement habituel du modele. L'ecart entre
    les deux est la mesure de sa regularite.
    """
    texts = list(answers)
    if not texts:
        return {
            "n": 0,
            "chars_mean": 0.0,
            "chars_median": 0.0,
            "chars_stdev": 0.0,
            "words_mean": 0.0,
            "sentences_mean": 0.0,
        }
    chars = [len(t) for t in texts]
    words = [len(t.split()) for t in texts]
    sentences = [len([s for s in _SENTENCE_END.split(t) if s.strip()]) for t in texts]
    return {
        "n": len(texts),
        "chars_mean": statistics.fmean(chars),
        "chars_median": statistics.median(chars),
        # stdev exige deux points ; une seule reponse a un ecart-type nul, pas
        # une erreur -- le rapport doit rester lisible sur un run interrompu.
        "chars_stdev": statistics.stdev(chars) if len(chars) > 1 else 0.0,
        "words_mean": statistics.fmean(words),
        "sentences_mean": statistics.fmean(sentences),
    }


def entity_coverage(answer: str, entities):
    """Part des entites attendues effectivement citees, ou None.

    None quand la question n'en attend AUCUNE -- 12 des 77 du gold set. Rendre
    0,0 ferait payer aux modeles une lacune du jeu de test ; l'appelant doit
    pouvoir exclure ces questions de la moyenne, et il ne le peut que si la
    non-mesure se distingue du zero.

    Une entite compte comme citee quand TOUS ses tokens significatifs sont
    presents. La moitie d'un nom propre n'est pas une demi-reponse : "un studio
    japonais" ne prouve pas que le modele a dit "Wit Studio".
    """
    if not entities:
        return None
    got = set(tokens(answer))
    # Une entite dont aucun token n'atteint le seuil ("AI", "OP") n'est pas
    # mesurable par ce tokeniseur : `all()` sur une liste vide rendrait True et
    # la compterait comme trouvee dans n'importe quelle reponse.
    measurable = [wanted for e in entities if (wanted := tokens(e))]
    if not measurable:
        return None
    found = sum(1 for wanted in measurable if all(t in got for t in wanted))
    return found / len(measurable)


def distinct_ratio(text: str, n: int = 2) -> float:
    """Part de n-grammes distincts. Bas = le texte se repete.

    Calcule sur les tokens de `answer_quality`, donc sans les mots de une ou
    deux lettres : ce sont eux qui se repetent le plus dans n'importe quel
    texte, et les garder ecraserait l'ecart entre un modele repetitif et un
    modele varie.
    """
    words = tokens(text)
    if len(words) < n:
        return 0.0
    grams = [tuple(words[i : i + n]) for i in range(len(words) - n + 1)]
    return len(set(grams)) / len(grams)


def shared_opening_rate(answers, k: int = _OPENING_TOKENS) -> float:
    """Part des reponses dont l'ouverture est partagee par au moins une autre.

    C'est la mesure du GABARIT : un modele qui commence toujours par « L'anime
    est X, produit par le studio Y » rend ici une valeur proche de 1.

    Les reponses trop courtes pour porter `k` tokens sont exclues du
    denominateur, pas comptees comme non-partagees : deux reponses vides ne
    prouvent pas que le modele varie son style.
    """
    keys = [tuple(t[:k]) for a in answers if len(t := tokens(a)) >= k]
    if len(keys) < 2:
        # Une seule reponse mesurable ne peut partager son ouverture avec
        # personne. Rendre autre chose que 0 ferait passer un run interrompu
        # apres une reponse pour un modele bloque sur un gabarit.
        return 0.0
    counts: dict = {}
    for key in keys:
        counts[key] = counts.get(key, 0) + 1
    return sum(c for c in counts.values() if c > 1) / len(keys)


def french_ratio(text: str) -> float:
    """Part de francais dans les mots grammaticaux : 1 = francais, 0 = anglais.

    Rend 0,5 -- « on ne sait pas » -- quand le texte n'en porte aucun. Un titre
    nu (« Cowboy Bebop, Sunrise, 1998 ») n'est ni francais ni anglais, et le
    declarer anglais serait une invention du mesureur.

    Le tokeniseur de `answer_quality` ne convient PAS ici : il ecarte les mots
    de moins de trois lettres, c'est-a-dire exactement "le", "la", "of", "is".
    """
    words = re.findall(r"[a-z']+", normalize(text))
    fr = sum(1 for w in words if w in _FRENCH_MARKERS)
    en = sum(1 for w in words if w in _ENGLISH_MARKERS)
    if fr + en == 0:
        return 0.5
    return fr / (fr + en)


def format_profile(answers) -> dict:
    """Taux de reponses vides, en gras, et en liste.

    Le taux de VIDES est le plus important des trois : une reponse vide n'est
    pas une reponse courte, et elle fausse toutes les autres mesures en silence
    si personne ne la compte.
    """
    texts = list(answers)
    if not texts:
        return {"n": 0, "empty_rate": 0.0, "bold_rate": 0.0, "bullet_rate": 0.0}
    total = len(texts)
    return {
        "n": total,
        "empty_rate": sum(1 for t in texts if not t.strip()) / total,
        "bold_rate": sum(1 for t in texts if "**" in t) / total,
        "bullet_rate": sum(1 for t in texts if _BULLET.search(t)) / total,
    }


def rejects_false_premise(answer: str) -> bool:
    """La reponse refuse-t-elle la premisse de la question ?

    Sur les 18 questions pieges du gold set, c'est CA la bonne reponse -- et
    c'est aussi la seule mesure qui les lit correctement : un refus ne partage
    presque aucun token avec une reference, donc son score de recouvrement est
    bas alors que le modele a eu raison.

    L'ouverture prime sur le contenu. Une reponse qui commence par « Oui »
    accepte la premisse, meme si elle contient une negation plus loin -- sans
    cette regle, « Oui, il utilise cette technique, et ce n'est pas la seule »
    serait compte comme un refus.
    """
    text = normalize(answer).strip()
    if _AFFIRMATIVE_OPENING.match(text):
        return False
    return bool(_REJECTION.search(text))
