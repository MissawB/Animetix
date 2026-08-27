"""Le vocabulaire du catalogue, rendu en français posable.

Les quatre catalogues servis parlent la langue de leur source : AniList et IGDB
en anglais, TMDB en français pour les genres et en anglais pour ses mots-clés.
Le formateur recopiait cette valeur telle quelle dans une phrase française, d'où
« Y a-t-il une dimension Slice of Life ? » ou « Ça parle de « Primarily Female
Cast » ? ». Ce module est la seule porte entre le catalogue et le joueur.

**Une valeur absente d'ici n'est pas posable.** C'est le seul moyen qu'aucun
anglais ne fuite : un repli « on affiche la valeur brute » rouvrirait le défaut
au premier tag non traduit. Le prix est mesuré — le pool de tags rétrécit à ce
que cette table couvre — et il est payé volontairement.

**Les traductions sont des fragments accordés**, pas des mots. Un genre porte
son partitif (« de l'action »), un tag son article (« des démons »), un thème
son défini (« la survie »), pour que les gabarits n'aient jamais à deviner le
genre grammatical ni à élider un article.

**Deux étiquettes qui rendent le même français sont le même attribut.** Les
catalogues doublonnent (« Magic » et « magic », « Comedy » et « Comédie ») ;
sans fusion le joueur se voyait poser deux fois la même question. La
canonicalisation se fait sur la traduction, pas sur l'orthographe source.
"""

import re
from typing import Dict, Optional

# Genres. Fragment partitif : les gabarits disent « C'est plutôt {} ? » ou
# « Il y a {} là-dedans ? », qui n'admettent ni article nu ni accord.
GENRES: Dict[str, str] = {
    "Action": "de l'action",
    "Adventure": "de l'aventure",
    "Aventure": "de l'aventure",
    "Action & Adventure": "de l'action et de l'aventure",
    "Animation": "de l'animation",
    "Arcade": "de l'arcade",
    "Card & Board Game": "du jeu de cartes ou de plateau",
    "Comedy": "de la comédie",
    "Comédie": "de la comédie",
    "Crime": "du polar",
    "Documentaire": "du documentaire",
    "Drama": "du drame",
    "Drame": "du drame",
    "Ecchi": "de l'ecchi",
    "Familial": "du film familial",
    "Fantasy": "de la fantasy",
    "Fantastique": "de la fantasy",
    "Fighting": "du jeu de combat",
    "Guerre": "de la guerre",
    "Hack and slash/Beat 'em up": "du beat'em up",
    "Hentai": "du hentai",
    "Histoire": "du récit historique",
    "Horror": "de l'horreur",
    "Horreur": "de l'horreur",
    "Indie": "du jeu indépendant",
    "Kids": "du programme pour enfants",
    "MOBA": "du MOBA",
    "Mahou Shoujo": "de la magical girl",
    "Mecha": "du mecha",
    "Music": "de la musique",
    "Musique": "de la musique",
    "Mystery": "du mystère",
    "Mystère": "du mystère",
    "News": "de l'information",
    "Platform": "du jeu de plateforme",
    "Point-and-click": "du point-and-click",
    "Psychological": "du récit psychologique",
    "Puzzle": "du casse-tête",
    "Racing": "de la course",
    "Real Time Strategy (RTS)": "de la stratégie en temps réel",
    "Reality": "de la téléréalité",
    "Role-playing (RPG)": "du jeu de rôle",
    "Romance": "de la romance",
    "Sci-Fi": "de la science-fiction",
    "Science-Fiction": "de la science-fiction",
    "Science-Fiction & Fantastique": "de la science-fiction",
    "Shooter": "du jeu de tir",
    "Simulator": "de la simulation",
    "Slice of Life": "de la tranche de vie",
    "Soap": "du feuilleton",
    "Sport": "du sport",
    "Sports": "du sport",
    "Strategy": "de la stratégie",
    "Supernatural": "du surnaturel",
    "Tactical": "du jeu tactique",
    "Talk": "du talk-show",
    "Thriller": "du thriller",
    "Turn-based strategy (TBS)": "de la stratégie au tour par tour",
    "Téléfilm": "du téléfilm",
    "Visual Novel": "du visual novel",
    "War & Politics": "de la guerre et de la politique",
    "Western": "du western",
}

# Thèmes (catalogue de jeux). Fragment défini : « Est-ce centré sur {} ? ».
THEMES: Dict[str, str] = {
    "4X (explore, expand, exploit, and exterminate)": "la stratégie 4X",
    "Action": "l'action",
    "Business": "la gestion d'entreprise",
    "Comedy": "l'humour",
    "Drama": "le drame",
    "Educational": "l'apprentissage",
    "Fantasy": "la fantasy",
    "Historical": "l'Histoire",
    "Horror": "l'horreur",
    "Kids": "le jeune public",
    "Mystery": "le mystère",
    "Non-fiction": "le documentaire",
    "Open world": "le monde ouvert",
    "Party": "le jeu de fête",
    "Romance": "la romance",
    "Sandbox": "le bac à sable",
    "Science fiction": "la science-fiction",
    "Stealth": "l'infiltration",
    "Survival": "la survie",
    "Thriller": "le suspense",
    "Warfare": "la guerre",
}

# Tags. Fragment nominal avec son article : « Est-ce qu'il y a {} ? ».
# La table couvre les étiquettes qui portent une question ; le reste du catalogue
# (6 800 tags distincts, l'essentiel à moins de dix fiches) sort du pool.
TAGS: Dict[str, str] = {
    "4-koma": "un format en quatre cases",
    "Achronological Order": "un récit dans le désordre",
    "Adoption": "une adoption",
    "Afterlife": "l'au-delà",
    "Age Gap": "une différence d'âge",
    "Age Regression": "un rajeunissement",
    "Aliens": "des extraterrestres",
    "Alternate Universe": "un univers alternatif",
    "Angels": "des anges",
    "Animals": "des animaux",
    "Anthropomorphism": "des animaux anthropomorphes",
    "Anti-Hero": "un antihéros",
    "Artificial Intelligence": "une intelligence artificielle",
    "Assassins": "des assassins",
    "Band": "un groupe de musique",
    "Battle Royale": "un battle royale",
    "Bisexual": "un personnage bisexuel",
    "Body Horror": "de l'horreur corporelle",
    "Body Swapping": "un échange de corps",
    "Boys' Love": "une romance entre garçons",
    "Bullying": "du harcèlement",
    "Chibi": "un style chibi",
    "Class Struggle": "une lutte des classes",
    "Coastal": "un décor côtier",
    "Cohabitation": "une cohabitation",
    "College": "la fac",
    "Coming of Age": "un passage à l'âge adulte",
    "Conspiracy": "un complot",
    "Cosmic Horror": "de l'horreur cosmique",
    "Crime": "un crime",
    "Crossdressing": "du travestissement",
    "Cult": "une secte",
    "Cultivation": "un art de la culture spirituelle",
    "Cute Boys Doing Cute Things": "de jeunes garçons au quotidien",
    "Cute Girls Doing Cute Things": "des jeunes filles au quotidien",
    "Cyberpunk": "du cyberpunk",
    "Death Game": "un jeu mortel",
    "Delinquents": "des délinquants",
    "Demons": "des démons",
    "Denpa": "une ambiance dérangée",
    "Detective": "une enquête policière",
    "Disability": "un handicap",
    "Dissociative Identities": "des identités multiples",
    "Dragons": "des dragons",
    "Drawing": "le dessin",
    "Dungeon": "un donjon",
    "Dystopian": "une dystopie",
    "Educational": "une visée pédagogique",
    "Elf": "des elfes",
    "Ensemble Cast": "un casting choral",
    "Environmental": "l'écologie",
    "Episodic": "un format épisodique",
    "Family Life": "la vie de famille",
    "Female Harem": "un harem féminin",
    "Female Protagonist": "une héroïne",
    "Food": "de la cuisine",
    "Foreign": "un cadre étranger",
    "Found Family": "une famille de cœur",
    "Fugitive": "une cavale",
    "Gangs": "des gangs",
    "Gender Bending": "un changement de genre",
    "Ghost": "un fantôme",
    "Gods": "des dieux",
    "Gore": "du gore",
    "Guns": "des armes à feu",
    "Gyaru": "une gyaru",
    "Henshin": "des transformations",
    "Heterosexual": "une romance hétérosexuelle",
    "Hikikomori": "un hikikomori",
    "Historical": "un cadre historique",
    "Idol": "des idoles",
    "Incest": "de l'inceste",
    "Isekai": "un isekai",
    "Iyashikei": "une ambiance apaisante",
    "Josei": "un ton josei",
    "Kaiju": "un kaiju",
    "Kemonomimi": "des personnages aux oreilles animales",
    "Kids": "un jeune public",
    "Kingdom Management": "la gestion d'un royaume",
    "Kuudere": "un personnage kuudere",
    "LGBTQ+ Themes": "des thèmes LGBTQ+",
    "Large Breasts": "une poitrine généreuse",
    "Lost Civilization": "une civilisation perdue",
    "Love Triangle": "un triangle amoureux",
    "Magic": "de la magie",
    "Maids": "des servantes",
    "Male Harem": "un harem masculin",
    "Male Protagonist": "un héros masculin",
    "Marriage": "un mariage",
    "Martial Arts": "des arts martiaux",
    "Medicine": "la médecine",
    "Medieval": "un décor médiéval",
    "Memory Manipulation": "une manipulation des souvenirs",
    "Meta": "un ton méta",
    "Military": "l'armée",
    "Monster Girl": "une fille-monstre",
    "Mythology": "de la mythologie",
    "Ninja": "des ninjas",
    "Nudity": "de la nudité",
    "Office Lady": "une employée de bureau",
    "Ojou-sama": "une héritière de bonne famille",
    "Orphan": "un orphelin",
    "Otaku Culture": "la culture otaku",
    "Parody": "une parodie",
    "Philosophy": "de la philosophie",
    "Police": "la police",
    "Politics": "de la politique",
    "Post-Apocalyptic": "un monde post-apocalyptique",
    "Primarily Adult Cast": "un casting surtout adulte",
    "Primarily Child Cast": "un casting surtout enfantin",
    "Primarily Female Cast": "un casting surtout féminin",
    "Primarily Male Cast": "un casting surtout masculin",
    "Primarily Teen Cast": "un casting surtout adolescent",
    "Psychosexual": "une tension psychosexuelle",
    "Rape": "un viol",
    "Real Robot": "un real robot",
    "Rehabilitation": "une reconstruction personnelle",
    "Reincarnation": "une réincarnation",
    "Religion": "la religion",
    "Revenge": "une vengeance",
    "Robots": "des robots",
    "Romance": "de la romance",
    "Royal Affairs": "une cour royale",
    "Rural": "un décor rural",
    "Samurai": "des samouraïs",
    "Satire": "de la satire",
    "School": "un cadre scolaire",
    "School Club": "un club scolaire",
    "Seinen": "un ton seinen",
    "Shapeshifting": "des métamorphoses",
    "Shoujo": "un ton shojo",
    "Shounen": "un ton shonen",
    "Slapstick": "un humour burlesque",
    "Slavery": "de l'esclavage",
    "Space": "l'espace",
    "Suicide": "un suicide",
    "Super Power": "des super-pouvoirs",
    "Super Robot": "un super robot",
    "Superhero": "un super-héros",
    "Surreal Comedy": "un humour absurde",
    "Survival": "de la survie",
    "Swordplay": "des combats à l'épée",
    "Teacher": "un professeur",
    "Terrorism": "du terrorisme",
    "Time Manipulation": "une manipulation du temps",
    "Time Skip": "une ellipse temporelle",
    "Tomboy": "un garçon manqué",
    "Tragedy": "une tragédie",
    "Travel": "un voyage",
    "Tsundere": "un personnage tsundere",
    "Twins": "des jumeaux",
    "Unrequited Love": "un amour à sens unique",
    "Urban": "un décor urbain",
    "Urban Fantasy": "de la fantasy urbaine",
    "Vampire": "un vampire",
    "Video Games": "des jeux vidéo",
    "Villainess": "une villainess",
    "Virtual World": "un monde virtuel",
    "War": "une guerre",
    "Witch": "une sorcière",
    "Work": "le monde du travail",
    "Yakuza": "des yakuzas",
    "Yandere": "un personnage yandere",
    "Youkai": "des yokai",
    "Yuri": "une romance entre filles",
    # Seconde passe. La première table a coûté 2,5 points de taux de réussite au
    # banc EIG (3 graines, 200 parties : 74,7 % -> 72,2 %), parce qu'elle laissait
    # 217 etiquettes hors pool sur le seul catalogue anime. Ces entrées sont les
    # plus lourdes de ce qui manquait, mesurées sur les quatre catalogues.
    "Amnesia": "une amnésie",
    "Anachronism": "un anachronisme",
    "Anthology": "un récit à sketches",
    "Arranged Marriage": "un mariage arrangé",
    "Athletics": "de l'athlétisme",
    "Boarding School": "un internat",
    "Chuunibyou": "du chuunibyou",
    "Classic Literature": "de la littérature classique",
    "Creature Taming": "de l'apprivoisement de créatures",
    "Curses": "une malédiction",
    "Cyborg": "un cyborg",
    "Dancing": "de la danse",
    "Drugs": "de la drogue",
    "Economics": "de l'économie",
    "Espionage": "de l'espionnage",
    "Fairy": "des fées",
    "Fashion": "la mode",
    "Femboy": "un garçon féminin",
    "Gambling": "des jeux d'argent",
    "Language Barrier": "une barrière de la langue",
    "MILF": "une femme mûre",
    "Mafia": "la mafia",
    "Monster Boy": "un garçon-monstre",
    "Necromancy": "de la nécromancie",
    "Nekomimi": "des oreilles de chat",
    "Noir": "une ambiance noire",
    "Office": "un bureau",
    "Outdoor Activities": "des activités de plein air",
    "Pandemic": "une pandémie",
    "Parenthood": "la parentalité",
    "Polyamorous": "une relation polyamoureuse",
    "Restaurant": "un restaurant",
    "Sadism": "du sadisme",
    "Ships": "des navires",
    "Steampunk": "du steampunk",
    "Tanned Skin": "une peau bronzée",
    "Time Loop": "une boucle temporelle",
    "Tokusatsu": "du tokusatsu",
    "Torture": "de la torture",
    "Writing": "l'écriture",
    "Wuxia": "du wuxia",
    "Zombie": "des zombies",
    # Mots-clés TMDB. Rendus vers le MÊME français que leur équivalent AniList
    # quand il existe : c'est ce qui les fusionne en un seul attribut.
    "1960s": "un cadre années 1960",
    "1980s": "un cadre années 1980",
    "acting": "le théâtre ou le cinéma",
    "adventure": "de l'aventure",
    "alien": "des extraterrestres",
    "artificial intelligence (a.i.)": "une intelligence artificielle",
    "biography": "une biographie",
    "demon": "des démons",
    "dark comedy": "un humour noir",
    "detective": "une enquête policière",
    "dysfunctional family": "une famille dysfonctionnelle",
    "dystopia": "une dystopie",
    "family": "la vie de famille",
    "family relationships": "la vie de famille",
    "fantasy": "de la fantasy",
    "fbi": "le FBI",
    "fight": "des combats",
    "friendship": "de l'amitié",
    "gangster": "des gangs",
    "hero": "un héros",
    "high school": "un cadre scolaire",
    "historical fiction": "un cadre historique",
    "horror": "de l'horreur",
    "investigation": "une enquête policière",
    "lgbt": "des thèmes LGBTQ+",
    "london, england": "un décor londonien",
    "los angeles, california": "un décor californien",
    "loss of loved one": "la perte d'un proche",
    "love": "de la romance",
    "murder": "un meurtre",
    "musical": "une comédie musicale",
    "neo-noir": "une ambiance néo-noir",
    "new york city": "un décor new-yorkais",
    "parent child relationship": "une relation parent-enfant",
    "period drama": "un drame d'époque",
    "post-apocalyptic future": "un monde post-apocalyptique",
    "psychological thriller": "un thriller psychologique",
    "robot": "des robots",
    "serial killer": "un tueur en série",
    "sibling relationship": "une fratrie",
    "sitcom": "une sitcom",
    "small town": "une petite ville",
    "space opera": "un space opera",
    "spacecraft": "un vaisseau spatial",
    "supernatural": "du surnaturel",
    "time travel": "un voyage dans le temps",
    "villain": "un méchant",
    "world war ii": "la Seconde Guerre mondiale",
    # Troisième passe, catalogue Movie. Les mots-clés TMDB sont le principal
    # descripteur d'un film — les genres y sont larges et les studios absents —
    # et les laisser dehors faisait tomber le PLAFOND du catalogue (part des
    # fiches qu'une politique parfaite pourrait identifier) de 91,3 % à 84,2 %.
    # Le rendement décroît vite : 25 entrées en récupèrent 2,6 points, 50 en
    # récupèrent 3,7, les 6 178 restantes moins de 2 de plus. D'où cette liste,
    # arrêtée là où la pente s'effondre.
    "19th century": "un cadre au XIXe siècle",
    "1930s": "un cadre années 1930",
    "1940s": "un cadre années 1940",
    "1970s": "un cadre années 1970",
    "adult animation": "de l'animation pour adultes",
    "android": "un androïde",
    "anti hero": "un antihéros",
    "betrayal": "une trahison",
    "california": "un décor californien",
    "cartoon": "du dessin animé",
    "christmas": "Noël",
    "creature": "une créature",
    "crime investigation": "une enquête policière",
    "criminal": "un criminel",
    "dark fantasy": "de la dark fantasy",
    "doctor": "un médecin",
    "dragon": "des dragons",
    "drug dealer": "un trafiquant de drogue",
    "dying and death": "la mort",
    "england": "un décor anglais",
    "escape": "une évasion",
    "fantasy world": "un monde imaginaire",
    "father daughter relationship": "une relation père-fille",
    "flashback": "des retours en arrière",
    "friends": "de l'amitié",
    "future": "un futur",
    "good versus evil": "un affrontement du bien et du mal",
    "heist": "un casse",
    "hospital": "un hôpital",
    "island": "une île",
    "japanese high school": "un cadre scolaire",
    "kidnapping": "un enlèvement",
    "lawyer": "un avocat",
    "loneliness": "de la solitude",
    "medical drama": "un drame médical",
    "monster": "un monstre",
    "murder investigation": "une enquête policière",
    "organized crime": "le crime organisé",
    "philosophical": "de la philosophie",
    "police detective": "une enquête policière",
    "police procedural": "une procédure policière",
    "psychological drama": "un drame psychologique",
    "psychopath": "un psychopathe",
    "racism": "du racisme",
    "romantic": "de la romance",
    "saving the world": "un monde à sauver",
    "school life": "un cadre scolaire",
    "scientist": "un scientifique",
    "secret identity": "une identité secrète",
    "secret organization": "une organisation secrète",
    "slice of life": "de la tranche de vie",
    "space travel": "un voyage spatial",
    "spy": "de l'espionnage",
    "superhero team": "une équipe de super-héros",
    "supernatural horror": "de l'horreur surnaturelle",
    "teen drama": "un drame adolescent",
    "teenager": "un adolescent",
    "thriller": "du suspense",
    "vigilante": "un justicier",
    "violence": "de la violence",
    "wizard": "un magicien",
}

# Traits de personnage. Les clés du jeu de données sont en snake_case ASCII —
# les accents et les apostrophes y ont été perdus, et « porte une epee » se lit
# mal. Elles sont treize en tout : les écrire à la main coûte moins qu'une règle.
# Contrairement aux tags, un trait absent d'ici n'est PAS écarté : il est déjà
# rédigé en français, le perdre coûterait du pouvoir discriminant pour rien.
FINE_TRAITS: Dict[str, str] = {
    "a_des_cheveux_blonds": "a les cheveux blonds",
    "affronte_des_demons": "affronte des démons",
    "est_le_plus_fort_de_l_humanite": "est le plus fort de l'humanité",
    "est_un_garcon": "est un garçon",
    "est_un_lyceen": "est un lycéen",
    "est_un_vampire": "est un vampire",
    "est_une_fille": "est une fille",
    "evolue_dans_un_autre_monde": "évolue dans un autre monde",
    "pilote_un_mecha": "pilote un mecha",
    "porte_une_epee": "porte une épée",
    "possede_des_super_pouvoirs": "possède des super-pouvoirs",
    "pratique_un_art_martial": "pratique un art martial",
    "utilise_la_magie": "utilise la magie",
}

TABLES: Dict[str, Dict[str, str]] = {
    "genre": GENRES,
    "tag": TAGS,
    "theme": THEMES,
}

# Espaces dont la valeur est déjà un fragment français prêt à poser (`era`,
# `origin`, `format`, `length`), ou un nom propre intraduisible (`studio`,
# `platform`), ou un trait de personnage déjà écrit en français (`fine`).
PASSTHROUGH_SPACES = frozenset(
    {"studio", "platform", "era", "origin", "format", "length", "fine"}
)


def fine_trait(key: str) -> Optional[str]:
    """Groupe verbal français pour un trait de personnage.

    Le repli n'invente rien : il défait le snake_case et recolle les élisions
    que celui-ci a écrasées (``de_l_humanite`` → ``de l'humanité`` côté table,
    ``d_une_ile`` → ``d'une ile`` côté repli). Il ne rétablit pas les accents —
    on ne les devine pas, on les écrit dans ``FINE_TRAITS``.
    """
    if not key:
        return None
    known = FINE_TRAITS.get(key.strip().lower())
    if known:
        return known
    phrase = key.replace("_", " ").strip().lower()
    if not phrase:
        return None
    return _ELISION.sub(r"\1'", phrase)


# Une lettre isolée devant un mot, dans un trait français, est toujours une
# élision : « de l humanite », « vient d une ile », « ce qu il cache ».
_ELISION = re.compile(r"\b(qu|[ldjnmtsc]) (?=\w)")


def _build_index() -> Dict[str, Dict[str, tuple]]:
    """Index insensible à la casse : étiquette → (étiquette canonique, français).

    L'étiquette canonique est la **première** de la table à rendre ce français ;
    tout ce qui rend la même chose s'y replie, ce qui fusionne « Magic » et
    « magic », « Comedy » et « Comédie », « Detective » et « investigation ».
    """
    index: Dict[str, Dict[str, tuple]] = {}
    for space, table in TABLES.items():
        first_key_for: Dict[str, str] = {}
        entries: Dict[str, tuple] = {}
        for label, french in table.items():
            canonical_label = first_key_for.setdefault(french, label)
            entries[label.strip().lower()] = (canonical_label, french)
        index[space] = entries
    return index


_INDEX = _build_index()


def canonical(space: str, value: str) -> Optional[str]:
    """Étiquette sous laquelle cette valeur entre au pool, ou None si hors table.

    Les espaces passthrough rendent la valeur inchangée : ils n'ont rien à
    fusionner et leur vocabulaire n'est pas fermé (284 studios, par exemple).
    """
    if space in PASSTHROUGH_SPACES:
        return value
    entry = _INDEX.get(space, {}).get(str(value).strip().lower())
    return entry[0] if entry else None


def translate(space: str, value: str) -> Optional[str]:
    """Fragment français accordé, ou None si la valeur n'est pas posable."""
    if space in PASSTHROUGH_SPACES:
        return value
    entry = _INDEX.get(space, {}).get(str(value).strip().lower())
    return entry[1] if entry else None


def is_askable(attribute: str) -> bool:
    """Cet attribut peut-il devenir une question française ?

    C'est le prédicat que le constructeur de pool applique : ce qui n'est pas
    posable ne doit pas entrer, sans quoi le moteur finirait par le choisir et
    le formateur n'aurait plus qu'un repli anglais à offrir.
    """
    if not attribute or ":" not in attribute:
        return False
    space, value = attribute.split(":", 1)
    return bool(value) and translate(space, value) is not None
