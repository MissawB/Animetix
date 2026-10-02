import random
from typing import Any, Optional

from . import lexicon

# Some catalogue entries have polluted micro_tags (e.g. an inference error string
# stored as a tag when the offline tagging pipeline ran without a compute unit).
# Such tags must never surface as questions like "possède le tag '<error>'".
_INVALID_TAG_MARKERS = (
    "aucune unité",
    "n'est disponible",
    "ollama",
    "no computational",
    "désolé",
    "sorry",
    "erreur",
    "error",
)

# Mots-clés TMDB qui décrivent la **fiche**, pas l'œuvre : sa place dans une
# franchise, son support d'origine, la façon dont elle a été produite. « Y a-t-il
# une scène post-générique ? » ne se répond pas quand on pense à une œuvre.
_FICHE_DESCRIPTORS = frozenset(
    {
        "duringcreditsstinger",
        "aftercreditsstinger",
        "sequel",
        "prequel",
        "spin off",
        "remake",
        "reboot",
        "anime",
        "live action",
        "3d animation",
        "cgi",
        "woman director",
        "marvel cinematic universe (mcu)",
        "long strip",
        "full color",
        "full cgi",
        "black and white",
    }
)

# Étiquettes d'humeur produites par le pipeline de sentiment. Elles qualifient la
# réaction attendue du spectateur et pas le contenu : deux joueurs qui pensent à
# la même œuvre ne répondent pas pareil à « est-ce intense ? ».
_MOOD_DESCRIPTORS = frozenset(
    {
        "absurd",
        "admiring",
        "adoring",
        "aggressive",
        "ambiguous",
        "amused",
        "angry",
        "appreciative",
        "assertive",
        "audacious",
        "awestruck",
        "bold",
        "cautionary",
        "cheerful",
        "comforting",
        "compassionate",
        "complex",
        "depressing",
        "dramatic",
        "enthusiastic",
        "excited",
        "exhilarated",
        "hilarious",
        "hopeful",
        "inspirational",
        "intense",
        "joyful",
        "melancholy",
        "mysterious",
        "nostalgic",
        "playful",
        "powerful",
        "reflective",
        "sentimental",
        "shocking",
        "suspenseful",
        "tense",
        "thoughtful",
        "tragic",
        "vibrant",
        "whimsical",
        "witty",
    }
)


def is_valid_micro_tag(tag: Any) -> bool:
    """A real micro-tag is a short thematic label, not a sentence or error."""
    if not isinstance(tag, str):
        return False
    t = tag.strip()
    if not t or len(t) > 50:
        return False
    low = t.lower()
    if low in _FICHE_DESCRIPTORS or low in _MOOD_DESCRIPTORS:
        return False
    if low.startswith("based on"):
        return False
    return not any(marker in low for marker in _INVALID_TAG_MARKERS)


class QuestionFormatter:
    """Habille un attribut du moteur en question française.

    Le formateur **ne sait pas inventer** : il rend ``None`` pour un attribut
    qu'il ne peut pas dire en français. C'est délibéré — l'ancien repli affichait
    la valeur brute du catalogue, et c'est par là que « Y a-t-il une dimension
    Slice of Life ? » atteignait le joueur. Le pool est filtré en amont par
    ``lexicon.is_askable`` ; ce ``None`` est la ceinture qui va avec.

    Chaque espace a plusieurs tournures, tirées au hasard à chaque question puis
    figées dans l'état de la partie. La contrainte que toutes respectent : le
    fragment inséré arrive **déjà accordé** du lexique, donc aucun gabarit n'a à
    accorder un article ni à deviner un genre grammatical.
    """

    TEMPLATES = {
        # Fragment partitif : « de l'action », « de la tranche de vie ».
        "genre": [
            "C'est plutôt {} ?",
            "On est sur {} ?",
            "Il y a {} là-dedans ?",
            "Dirais-tu que c'est {} ?",
        ],
        # Fragment nominal avec article : « des démons », « de la magie ».
        "tag": [
            "Est-ce qu'il y a {} ?",
            "On y trouve {} ?",
            "Y a-t-il {} ?",
            "L'histoire comporte-t-elle {} ?",
        ],
        # Fragment défini : « la survie », « le monde ouvert ».
        "theme": [
            "Est-ce centré sur {} ?",
            "Le thème central, c'est {} ?",
            "Est-ce que ça repose surtout sur {} ?",
        ],
        # Nom propre, servi tel quel.
        "studio": [
            "C'est signé {} ?",
            "Est-ce que le studio {} a travaillé dessus ?",
            "Le studio {} est-il derrière l'œuvre ?",
        ],
        # Fragment déjà prêt : « avant 1990 », « dans les années 2010 ».
        "era": [
            "Est-ce sorti {} ?",
            "L'œuvre est-elle sortie {} ?",
            "C'est sorti {} ?",
        ],
        # « adaptée d'un manga » / « une création originale ».
        "origin": [
            "Est-ce {} ?",
            "Dirais-tu que c'est {} ?",
            "L'œuvre est-elle {} ?",
        ],
        # « une série télévisée » / « un film ».
        "format": [
            "Est-ce {} ?",
            "On est bien sur {} ?",
        ],
        # « moins de 13 épisodes » / « entre 13 et 26 épisodes ».
        "length": [
            "Est-ce que ça fait {} ?",
            "L'œuvre compte-t-elle {} ?",
        ],
        # Famille de machines, pas modèle exact : « Nintendo », « PC », « mobile ».
        "platform": [
            "Est-ce sorti sur {} ?",
            "Peut-on y jouer sur {} ?",
            "Le titre est-il disponible sur {} ?",
        ],
    }

    # Un trait de personnage est un groupe verbal (« est une fille », « pilote un
    # mecha ») : chaque gabarit lui donne un sujet. L'ancien « {q} ? » n'en avait
    # aucun et produisait « Est une fille ? ».
    # Univers Personnages : le joueur pense à un personnage.
    FINE_TEMPLATES = [
        "Ton personnage {} ?",
        "Est-ce que ton perso {} ?",
        "Dirais-tu que ton personnage {} ?",
    ]
    # Univers d'œuvres : le trait vient des tags de l'œuvre et décrit son
    # personnage principal. « Ton personnage est un garçon ? » était posé
    # alors qu'Akinetix devinait une œuvre (partie du 2026-10-02).
    PROTAGONIST_TEMPLATES = [
        "Le personnage principal {} ?",
        "Est-ce que le personnage principal {} ?",
        "Dirais-tu que le protagoniste {} ?",
    ]

    def format(self, attribute: str, media_type: str = "Anime") -> Optional[str]:
        """Question française pour cet attribut, ou None s'il n'est pas posable.

        `media_type` : l'univers de la partie. Il ne change que les traits fins.
        """
        if not attribute or ":" not in attribute:
            return None

        attr_type, attr_val = attribute.split(":", 1)
        if not attr_val:
            return None

        if attr_type == "fine":
            # Trait en snake_case ASCII, ex: porte_une_epee -> « porte une épée ».
            phrase = lexicon.fine_trait(attr_val)
            if not phrase:
                return None
            templates = (
                self.FINE_TEMPLATES
                if media_type == "Character"
                else self.PROTAGONIST_TEMPLATES
            )
            return random.choice(templates).format(phrase)  # nosec B311

        variants = self.TEMPLATES.get(attr_type)
        if not variants:
            return None

        french = lexicon.translate(attr_type, attr_val)
        if french is None:
            return None
        return random.choice(variants).format(french)  # nosec B311
