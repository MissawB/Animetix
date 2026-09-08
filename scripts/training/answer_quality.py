"""Mesurer si le fine-tune SAIT quelque chose, pas seulement s'il est propre.

POURQUOI CE MODULE EXISTE.
La barriere avait deux axes, et aucun ne repondait a la question qu'on pose
vraiment. La corruption (43 reponses) mesure la FORME. L'exactitude reposait
sur TROIS sondes notees par sous-chaine -- assez pour attraper un modele cassé,
pas pour distinguer deux modeles sains. Le verdict du 2026-09-08 l'a montre :
stock 3/3, fine-tune 3/3, et l'une des trois "bonnes" reponses du fine-tune
esquivait la question en listant des personnages, en passant parce que le mot
attendu s'y trouvait quand meme.

Or le jeu retenu porte 788 exemples AVEC LEUR REPONSE DE REFERENCE, et la
barriere n'en lisait que les questions. Toute la puissance statistique dont
l'axe des faits manquait etait deja sur le disque.

LES DEUX MESURES, ET POURQUOI DEUX.

`token_f1` est la mesure standard (SQuAD) : recouvrement des tokens normalises.
Elle est SENSIBLE AU STYLE, et ici ce n'est pas neutre -- le stock est verbeux
et se fait couper a 200 jetons, le fine-tune est bref. Une precision basse
punit la verbosite, donc cette mesure FAVORISE mecaniquement le fine-tune.
On la rapporte, on ne s'y fie pas seule.

`weighted_recall` est la mesure de CONNAISSANCE. Elle ne regarde que le
rappel -- une reponse longue n'est pas penalisee -- et pondere chaque token de
la reference par son IDF sur le jeu retenu lui-meme. Les mots rares ("Fremy",
"Rokka", "Sunrise") pesent lourd, les mots communs ("dans", "the", "anime")
ne pesent presque rien. Elle demande donc : les FAITS de la reference
apparaissent-ils dans la reponse, quelle qu'en soit la formulation.

Aucune dependance : la barriere ne doit pas tirer de pile NLP pour compter des
mots.
"""

import math
import re
import unicodedata

# Mots de 1 ou 2 lettres exclus : ils ne portent pas de fait et gonflent le
# denominateur. Le seuil n'est pas un reglage esthetique -- avec eux, deux
# reponses sans aucun nom propre commun peuvent afficher un recouvrement de 40 %.
_MIN_TOKEN = 3
_TOKEN = re.compile(r"[0-9a-z]+")


def normalize(text: str) -> str:
    """Minuscules, accents retires, ponctuation reduite a des espaces.

    Les accents partent parce que les deux cotes de la comparaison ne les
    ecrivent pas pareil -- un modele qui repond "Shonen" et une reference qui
    dit "Shonen" avec un accent portent le meme fait.
    """
    folded = unicodedata.normalize("NFKD", text.lower())
    return "".join(char for char in folded if not unicodedata.combining(char))


def tokens(text: str) -> list:
    """Les tokens retenus d'un texte : alphanumeriques, au moins 3 caracteres."""
    return [t for t in _TOKEN.findall(normalize(text)) if len(t) >= _MIN_TOKEN]


def token_f1(answer: str, reference: str) -> float:
    """F1 des tokens (SQuAD). SENSIBLE AU STYLE -- voir le docstring du module.

    Comptage avec MULTIPLICITE : un mot repete trois fois dans la reference et
    une fois dans la reponse ne compte qu'une fois. Sans ca, une reponse qui
    martele un mot juste gonflerait son score.
    """
    got, want = tokens(answer), tokens(reference)
    if not got or not want:
        return 0.0
    common = 0
    pool = list(want)
    for token in got:
        if token in pool:
            pool.remove(token)
            common += 1
    if common == 0:
        return 0.0
    precision = common / len(got)
    recall = common / len(want)
    return 2 * precision * recall / (precision + recall)


def inverse_document_frequency(references) -> dict:
    """IDF de chaque token sur le corpus des references du jeu retenu.

    Calcule sur le jeu retenu LUI-MEME, et pas sur un corpus externe : ce qui
    compte est la rarete DANS CE DOMAINE. "anime" est un mot rare en francais
    general et parfaitement banal ici ; le lester comme un nom propre fausserait
    la mesure dans le sens qui flatte les deux modeles.
    """
    total = len(references)
    if total == 0:
        return {}
    seen: dict = {}
    for reference in references:
        for token in set(tokens(reference)):
            seen[token] = seen.get(token, 0) + 1
    # +1 au numerateur et au denominateur : un token present partout garde un
    # poids strictement positif, sinon il disparaitrait de la mesure au lieu
    # d'y peser peu.
    return {
        token: math.log((total + 1) / (count + 1)) + 1.0
        for token, count in seen.items()
    }


def weighted_recall(answer: str, reference: str, idf: dict) -> float:
    """Part du CONTENU de la reference retrouvee dans la reponse, ponderee IDF.

    RAPPEL SEUL, et c'est le point : une reponse longue n'est pas penalisee.
    C'est ce qui rend cette mesure comparable entre un modele verbeux et un
    modele bref, la ou `token_f1` les departage sur la longueur.

    Un token absent de `idf` (jamais vu dans les references) recoit le poids
    maximal du corpus : c'est un mot que seule cette reference porte, donc le
    plus discriminant qui soit.
    """
    want = set(tokens(reference))
    if not want:
        return 0.0
    got = set(tokens(answer))
    fallback = max(idf.values()) if idf else 1.0
    total = sum(idf.get(token, fallback) for token in want)
    if total == 0:
        return 0.0
    found = sum(idf.get(token, fallback) for token in want if token in got)
    return found / total


def paired_comparison(stock_scores, finetune_scores) -> dict:
    """Comparaison APPARIEE : item par item, qui gagne.

    Une moyenne cache la variance : deux modeles a 0,42 peuvent etre identiques
    ou se battre a chaque question. On compte donc les victoires, et on rend la
    p-valeur bilaterale d'un test des signes -- la probabilite d'observer un
    ecart au moins aussi grand si les deux modeles se valaient.

    Les egalites sont EXCLUES du test, comme le veut le test des signes : elles
    n'apportent aucune information sur le sens de l'ecart. Elles restent
    comptees et rapportees, parce qu'une majorite d'egalites veut dire que la
    mesure ne discrimine pas -- et ca, il faut le voir.
    """
    if len(stock_scores) != len(finetune_scores):
        raise ValueError(
            f"comparaison appariee sur des listes de tailles differentes "
            f"({len(stock_scores)} contre {len(finetune_scores)}) : les scores "
            "ne portent pas sur les memes questions."
        )
    # `strict=True` bien que les longueurs viennent d'etre verifiees : si
    # ce garde disparaissait un jour, `zip` tronquerait en silence et la
    # comparaison porterait sur un sous-ensemble sans le dire.
    pairs = list(zip(stock_scores, finetune_scores, strict=True))
    wins = sum(1 for s, f in pairs if f > s)
    losses = sum(1 for s, f in pairs if f < s)
    ties = len(stock_scores) - wins - losses
    return {
        "n": len(stock_scores),
        "wins": wins,
        "losses": losses,
        "ties": ties,
        "stock_mean": _mean(stock_scores),
        "finetune_mean": _mean(finetune_scores),
        "p_value": sign_test_p_value(wins, losses),
    }


def _mean(values) -> float:
    return sum(values) / len(values) if values else 0.0


def sign_test_p_value(wins: int, losses: int) -> float:
    """p bilaterale du test des signes, calculee exactement.

    Pas d'approximation normale : sur 40 questions elle derape, et une barriere
    qui rend un verdict apres 35 h de GPU ne doit pas dependre d'une
    approximation valable "a partir de 30 environ". La loi binomiale a p=0,5
    se calcule en quelques lignes.

    Rend 1.0 quand il n'y a aucune paire discriminante : aucune information
    n'est aucune preuve, et surtout pas une preuve d'egalite.
    """
    trials = wins + losses
    if trials == 0:
        return 1.0
    extreme = min(wins, losses)
    tail = sum(math.comb(trials, k) for k in range(extreme + 1)) / (2**trials)
    return min(1.0, 2 * tail)
