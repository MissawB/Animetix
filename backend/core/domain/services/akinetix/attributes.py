"""Les axes de question, dérivés d'une fiche de catalogue.

Source unique de vérité : le moteur en dérivait la même chose à **trois**
endroits (le proposeur de question, le vérificateur de réponse, le constructeur
du pool), et c'est exactement ainsi que l'espace ``theme:`` a pu rester vide sur
les quatre catalogues sans que rien ne le signale. Tout passe désormais par
``item_attribute_set``.

**La règle d'entrée d'un attribut**, mesurée le 2026-08-10 sur les catalogues
servis : il doit faire une question qu'un joueur peut *répondre* et qui *partage*
le catalogue. Les deux critères ont éliminé des candidats :

- le **casting** d'un film — 2019 noms, aucun au-delà de 1 % des fiches : chaque
  question trancherait 1 contre 99, sur des seconds rôles que personne ne cite ;
- le **nombre d'épisodes brut** — la moitié du catalogue anime est à 12 pile,
  « fait-il exactement 24 épisodes ? » ne se répond pas. Passé en tranches ;
- la **machine exacte** d'un jeu — 63 références jusqu'à « Satellaview ».
  Regroupée en familles : « sorti sur Nintendo ? » se répond, pas « sur New
  Nintendo 3DS ? ».
"""

from typing import Dict, List, Optional, Set

from . import lexicon
from .question_formatter import is_valid_micro_tag

# `source` d'AniList. La valeur stockée est un fragment de phrase prêt à poser,
# comme pour `era` : « Est-ce {} ? ». OTHER est volontairement absent — une
# question sur « autre » n'a pas de réponse.
SOURCE_LABELS: Dict[str, str] = {
    "MANGA": "adaptée d'un manga",
    "LIGHT_NOVEL": "adaptée d'un light novel",
    "ORIGINAL": "une création originale",
    "VISUAL_NOVEL": "adaptée d'un visual novel",
    "VIDEO_GAME": "adaptée d'un jeu vidéo",
    "NOVEL": "adaptée d'un roman",
    "COMIC": "adaptée d'un comic",
    "DOUJINSHI": "adaptée d'un doujinshi",
}

# Le catalogue « Movie » servi est à 79 % des séries : la distinction est à la
# fois la plus répondable du lot et un partage 79/21.
FORMAT_LABELS: Dict[str, str] = {
    "TV": "une série télévisée",
    "MOVIE": "un film",
}

# Tranches de longueur. Bornes choisies sur les usages du médium (un cour = 12
# ou 13 épisodes, deux cours = 24 à 26), pas sur les quantiles du catalogue :
# elles doivent parler au joueur, pas équilibrer le partage.
EPISODE_BANDS = (
    (13, "moins de 13 épisodes"),
    (27, "entre 13 et 26 épisodes"),
    (None, "plus de 26 épisodes"),
)

# Familles de machines. Une famille n'entre que si un joueur s'y identifie ;
# Stadia, Amiga, Arcade ou Dreamcast n'y sont pas — trop rares ou trop peu
# identitaires pour porter une question.
PLATFORM_FAMILIES: Dict[str, tuple] = {
    "PlayStation": ("playstation", "psp", "ps vita"),
    "Xbox": ("xbox",),
    "Nintendo": (
        "nintendo",
        "wii",
        "game boy",
        "famicom",
        "satellaview",
        "virtual boy",
    ),
    "PC": ("pc (", "mac", "linux", "dos"),
    "mobile": ("ios", "android", "windows phone"),
}


def item_era(item: Dict) -> Optional[str]:
    """Tranche temporelle, formulée pour la question « Est-ce sorti {} ? »."""
    year = item.get("year")
    if year is None:
        return None
    try:
        y = int(year)
    except (TypeError, ValueError):
        return None
    if y < 1990:
        return "avant 1990"
    if y < 2000:
        return "dans les années 1990"
    if y < 2010:
        return "dans les années 2000"
    if y < 2020:
        return "dans les années 2010"
    return "dans les années 2020"


def item_tags(item: Dict) -> List[str]:
    """Tags thématiques d'une œuvre, canoniques et posables en français.

    Fusionne le champ riche ``tags`` (tags AniList) avec ``micro_tags``, écarte
    les entrées polluées (pipeline de tagging lancé sans unité de calcul) puis
    passe le reste par le lexique. Deux conséquences voulues :

    - un tag **hors lexique disparaît**. Il n'a pas de phrase française, et le
      servir en anglais est précisément le défaut qu'on corrige ;
    - deux orthographes d'une même notion — le catalogue porte « Magic » (AniList)
      et « magic » (TMDB) — **se replient sur une seule** étiquette, sinon le
      joueur se voit poser deux fois « Est-ce qu'il y a de la magie ? ».
    """
    raw = list(item.get("tags") or []) + list(item.get("micro_tags") or [])
    canonical = [lexicon.canonical("tag", t) for t in raw if is_valid_micro_tag(t)]
    return sorted({t for t in canonical if t})


def item_length(item: Dict) -> Optional[str]:
    """Tranche de longueur d'une série, ou None si le compte n'a pas de sens."""
    raw = item.get("episode_count")
    if raw is None:
        return None
    try:
        episodes = int(raw)
    except (TypeError, ValueError):
        return None
    if episodes < 1:
        return None
    for upper, label in EPISODE_BANDS:
        if upper is None or episodes < upper:
            return label
    return None


def platform_family(raw: str) -> Optional[str]:
    """Famille de machines d'une plateforme, ou None si elle n'en a pas.

    La comparaison est en minuscules et par fragment : le catalogue écrit
    « PC (Microsoft Windows) », « Super Famicom » ou « Xbox Series X|S ».
    """
    low = str(raw).lower()
    for family, needles in PLATFORM_FAMILIES.items():
        if any(needle in low for needle in needles):
            return family
    return None


def item_themes(item: Dict) -> List[str]:
    """Thèmes d'une œuvre, aux DEUX emplacements où le catalogue les range.

    Le moteur ne lisait que ``metadata.themes`` ; le catalogue de jeux les porte
    à la racine, sur 498 fiches sur 500. L'espace ``theme:`` n'était pas vide
    faute de données — il était vide faute d'être lu au bon endroit.
    """
    themes = list(item.get("themes") or [])
    meta = item.get("metadata")
    if isinstance(meta, dict):
        themes += list(meta.get("themes") or [])
    canonical = [lexicon.canonical("theme", t) for t in themes if t]
    return sorted({t for t in canonical if t})


# Traits fins d'un PERSONNAGE, saisis à la main pour lui (identifiant de
# personnage AniList). `akinetix_attributes.json`, lui, est indexé par
# identifiant d'ŒUVRE et dérivé des tags de l'œuvre (« male protagonist » →
# `est_un_garcon`) : appliqué tel quel en univers Personnages, il prêtait à
# 527 personnages les traits de l'œuvre de même numéro (Lelouch, n° 417,
# « est une fille » ; Killua, n° 27, « est un vampire » — 2026-10-02).
CHARACTER_FINE_TRAITS: Dict[str, Dict[str, bool]] = {
    "45627": {"est_le_plus_fort_de_l_humanite": True},  # Levi
    "268677": {"a_des_cheveux_blonds": True},  # Rintarou Tsumugi
    "16058": {"a_des_cheveux_blonds": True},  # Shin
}

CHARACTER_UNIVERSE = "Character"


def fine_attributes_for(raw: Dict, media_type: str) -> Dict:
    """Les traits fins valables dans cet univers.

    Personnages : la table ci-dessus, jamais le fichier (indexé par œuvre).
    Œuvres : le fichier, sans les trois entrées de personnage qu'il contenait
    encore (leurs numéros pourraient désigner une œuvre).
    """
    if media_type == CHARACTER_UNIVERSE:
        return dict(CHARACTER_FINE_TRAITS)
    return {k: v for k, v in (raw or {}).items() if k not in CHARACTER_FINE_TRAITS}


def item_attribute_set(item: Dict, fine_attributes: Dict) -> Set[str]:
    """Tous les attributs qu'une fiche satisfait. Source unique de vérité."""
    attrs: Set[str] = set()

    for genre in item.get("genres") or []:
        # Hors lexique, pas de question : les genres arrivent en anglais
        # d'AniList et d'IGDB, en français de TMDB, et « Comedy » comme
        # « Comédie » se replient sur une seule étiquette.
        canonical_genre = lexicon.canonical("genre", genre)
        if canonical_genre:
            attrs.add(f"genre:{canonical_genre}")
    for tag in item_tags(item):
        attrs.add(f"tag:{tag}")
    for studio in item.get("studios") or []:
        attrs.add(f"studio:{studio}")
    for theme in item_themes(item):
        attrs.add(f"theme:{theme}")

    origin = SOURCE_LABELS.get(str(item.get("source") or "").upper())
    if origin:
        attrs.add(f"origin:{origin}")

    media_format = FORMAT_LABELS.get(str(item.get("format") or "").upper())
    if media_format:
        attrs.add(f"format:{media_format}")

    length = item_length(item)
    if length:
        attrs.add(f"length:{length}")

    for platform in item.get("platforms") or []:
        family = platform_family(platform)
        if family:
            attrs.add(f"platform:{family}")

    item_fine = fine_attributes.get(str(item.get("id")), {})
    if isinstance(item_fine, dict):
        for key, value in item_fine.items():
            if value:
                attrs.add(f"fine:{key}")

    era = item_era(item)
    if era:
        attrs.add(f"era:{era}")

    return attrs
