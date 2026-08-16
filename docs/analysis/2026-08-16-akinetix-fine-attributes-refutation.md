# Akinetix — pourquoi élargir `fine:` ne pouvait rien rapporter

**2026-08-16.** Outils : [`fine_regimes.py`](../../scripts/benchmark/akinetix_eig/fine_regimes.py)
(plafond par régime, rejouable) et [`bench.py`](../../scripts/benchmark/akinetix_eig/bench.py)
(banc apparié). Propriété encodée en CI :
[`test_akinetix_fine_regimes.py`](../../tests/benchmark/test_akinetix_fine_regimes.py).
Fait suite à [`2026-08-09-akinetix-eig-prod-benchmark.md`](2026-08-09-akinetix-eig-prod-benchmark.md).

## Le résultat, en une phrase

Le chantier « `fine:` est quasi vide, élargissons la table de règles » **ne pouvait pas
aboutir**, et pas pour une raison de dosage : un trait dérivé des tags est une **fonction
déterministe d'attributs déjà présents dans la signature**, donc il ne sépare jamais deux
œuvres que les tags confondaient. Le plafond de réussite est **rigoureusement invariant**.
Mesuré sur les quatre catalogues servis, il est identique au centième près entre « sans
`fine:` », « le fichier actuel » et « 30 traits dérivés ».

## Ce que ce rapport corrige

L'entrée TODO du 2026-08-10 lisait la faible couverture de `fine:` (11 attributs distincts,
690 œuvres sur 2181) comme **un manque de données à combler**. C'était le bon constat et la
mauvaise cause. Le fichier n'est pas maigre par étroitesse de la table : il est maigre
parce que **le pipeline qui devait le remplir n'a jamais tourné**.

## La démonstration

Le plafond vaut exactement `signatures distinctes / N` — une propriété du catalogue, pas de
l'algorithme. Une signature est l'ensemble des attributs d'une œuvre.

Soit deux œuvres A et B de signature identique. La dérivation calcule ses traits à partir
des genres et tags valides, c'est-à-dire d'un **sous-ensemble de cette signature** — le
module partage volontairement le filtre `is_valid_micro_tag` avec `item_tags` pour que ce
soit vrai par construction. A et B ayant le même signal, elles reçoivent les mêmes traits,
donc leurs signatures restent égales. Le nombre de signatures distinctes ne bouge pas.

Ce raisonnement ne dépend ni du catalogue ni du nombre de règles. Cent règles ne valent pas
mieux qu'une : c'est ce que vérifie
`test_the_ceiling_is_insensitive_to_the_number_of_derived_traits`.

## Le plafond, mesuré

Substrat JSON, trois régimes sur le **même** catalogue, donc strictement comparables.

| Catalogue | sans `fine:` | fichier actuel | 30 traits dérivés |
|---|---|---|---|
| Anime/Normal | 100,00 % | 100,00 % | 100,00 % |
| Anime/Impossible | 100,00 % | 100,00 % | 100,00 % |
| Manga/Normal | 100,00 % | 100,00 % | 100,00 % |
| Manga/Impossible | 98,15 % | 98,15 % | 98,15 % |
| Movie/Normal | 97,60 % | 97,60 % | 97,60 % |
| Movie/Impossible | 91,31 % | 91,31 % | 91,31 % |
| **Game/Normal** | 92,60 % | **93,60 %** | 92,60 % |
| **Game/Impossible** | 92,60 % | **93,60 %** | 92,60 % |

**Game est l'exception qui démontre la règle.** C'est le seul catalogue où `fine:` fait
bouger le plafond — et le seul qui ne porte **aucun tag** (0 fiche sur 500). Ses traits ne
sont donc pas dérivés : ce sont des restes du pipeline LLM. Cinq œuvres de plus sont
séparées. Symétriquement, la table élargie y fait **moins bien** que le fichier actuel,
parce qu'elle remplace de l'information extérieure par des redondances.

## Le jeu, mesuré

Banc apparié : même catalogue, même plan de cibles, mêmes graines d'oracle ; le seul
facteur qui varie est la table `fine:`. L'appariement est vérifié par assertion (les deux
régimes doivent exposer la même liste d'items). Bras `eig+resume`, celui en service.

| Catalogue | oracle | actuel | dérivé 30 | écart |
|---|---|---|---|---|
| Anime/Normal | véridique | 100 % — 10,56 t | 100 % — 10,47 t | tours +0,08 [−0,12, +0,29] |
| Anime/Normal | bruité dk0,2 | 86,7 % | 84,2 % | McNemar p = 0,68 |
| Manga/Normal | véridique | 100 % — 10,46 t | 100 % — 10,52 t | tours −0,06 [−0,27, +0,15] |
| Manga/Normal | bruité dk0,2 | 82,2 % | 83,6 % | p = 0,55 (n = 500) |
| Movie/Normal | véridique | 100 % — 10,78 t | 100 % — 10,88 t | tours −0,11 [−0,30, +0,08] |
| Movie/Normal | bruité dk0,2 | 72,5 % | 75,8 % | p = 0,57 |
| Game/Normal | véridique | 99,2 % — 11,23 t | 98,3 % — 11,73 t | tours **−0,50 [−0,99, −0,01]** |
| Game/Normal | bruité dk0,2 | 72,5 % | 65,8 % | p = 0,18 |
| Manga/Impossible | bruité dk0,2 | 56,8 % | 59,4 % | p = 0,34 (n = 500) |

n = 120 parties sauf mention. Sous oracle véridique, les intervalles sont **serrés et
centrés sur zéro** : il n'y a pas d'effet caché sous le bruit d'échantillonnage. Le seul
intervalle qui exclut zéro est Game, **dans le sens défavorable**.

Sous bruit, les écarts changent de signe selon le média — profil du hasard, pas d'un effet.
La ligne la plus favorable a été rejouée : Manga/Normal donnait **+6,7 points (p = 0,12) à
n = 120**, et retombe à **+1,4 point (p = 0,55) à n = 500**. C'était du bruit.

## Ce qu'on a trouvé en cherchant

`fine:` n'a jamais été conçu comme un espace de règles. Son producteur est
[`extract_akinetix_attributes.py`](../../backend/pipeline/characters/extract_akinetix_attributes.py) :
un pipeline LLM qui lit une **biographie de personnage** et en tire 10 à 15 questions
binaires. Il commence par `if not BRAIN_URL: return None` — c'est-à-dire qu'il n'a jamais
rien produit, le brain n'étant pas déployé. Les deux traits résiduels du fichier,
`a_des_cheveux_blonds` (2 œuvres) et `est_le_plus_fort_de_l_humanite` (1), sont ses seules
traces.

La matière première, elle, est là : **36 538 biographies** dans
`data/processed/refined_characters.json`, sur **38 668 personnages** et **7816 œuvres**
distinctes. Elles portent exactement ce que les tags n'ont pas — « humanity's strongest
soldier », « clean-freak ». Réserves avant d'y toucher : le champ `traits` de ces fiches est
**vide sur les 38 668** (rien n'a été extrait), et `origin` référence les œuvres **par
titre**, pas par id — il faudra un appariement titre → id AniList.

La commande [`expand_akinetix_fine_attributes`](../../backend/api/animetix/management/commands/expand_akinetix_fine_attributes.py)
est un pis-aller écrit pour contourner cette panne. Elle a fait ce qu'elle pouvait ; ce
rapport montre qu'elle ne pouvait, par construction, rien ajouter.

## Ce qui a changé de nature depuis le 2026-08-10

Les quatre axes ajoutés ce jour-là (`origin:`, `format:`, `length:`, `platform:`) ont réglé
le problème de plafond : **tous les catalogues sont désormais à 91 % ou plus**, et l'oracle
véridique donne **100 % de réussite** partout sauf Game (99,2 %). L'espace d'attributs
n'est plus le facteur limitant du jeu.

Ce qui coûte des parties aujourd'hui, c'est le **bruit** : à dk 0,2 la réussite tombe à
72,5 % sur Movie/Normal et **56,8 % sur Manga/Impossible**. Trente à quarante points se
perdent là, contre zéro à gagner du côté des attributs dérivés.

Cela laisse à `fine:` **un** bénéfice plausible : une question sur le personnage se répond
mieux qu'une question sur un tag AniList, donc moins d'ignorance et moins d'erreurs. C'est
précisément ce que le banc **ne sait pas mesurer** — son bruit est indépendant de la
formulation de la question. Le dire autrement serait surinterpréter.

## Réserves

**Substrat JSON, pas SQL.** Le chemin de production (`get_catalog_by_type`) était
indisponible ici : `get_container()` lève `ConfigurationError: BRAIN_API_URL is not
configured`. Les deux substrats ne sont pas interchangeables — `micro_tags` est plein côté
JSON, vide côté SQL — et les plafonds publiés ici diffèrent d'ailleurs de ceux du
2026-08-09 (Movie/Normal 97,60 % ici contre 99,9 % alors). **Cela n'affaiblit pas la
conclusion** : l'invariance du plafond est une propriété de la dérivation, vraie sur tout
substrat, et le test en CI la vérifie indépendamment de toute donnée. Les chiffres de
réussite, eux, ne doivent pas être comparés à ceux du rapport du 2026-08-09.

**Ce que ce rapport ne dit pas.** Il ne dit pas que `fine:` est inutile — il dit qu'on ne
peut pas le remplir en le dérivant de ce qu'on a déjà. Il ne dit pas non plus que la voie
des biographies rapporterait : le plafond n'étant plus limitant, son gain porterait sur la
répondabilité, qui reste non mesurée.
