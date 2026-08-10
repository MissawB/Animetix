# Akinetix — ce que la sélection EIG a réellement apporté

**2026-08-09.** Banc : [`scripts/benchmark/akinetix_eig/`](../../scripts/benchmark/akinetix_eig/).
Protocole : [`docs/specs/2026-08-09-akinetix-eig-prod-benchmark-design.md`](../specs/2026-08-09-akinetix-eig-prod-benchmark-design.md).
Chiffres bruts : [`2026-08-09-akinetix-eig-prod-benchmark.json`](2026-08-09-akinetix-eig-prod-benchmark.json).

## Le résultat, en une phrase

Le changement du 2026-08-06 a produit un gain **large et solide** — jusqu'à
**55,3 % → 73,3 %** de réussite à Impossible. Mais ce gain **ne vient pas du critère de
gain d'information**. Il vient de ce que l'ancienne heuristique ne regardait que **les 200
premiers attributs** d'un pool qui en compte jusqu'à 688. À pool égal, le critère
d'information ne bat pas le critère d'équilibre qu'il a remplacé : **aucune différence
significative, dans aucune des **24 comparaisons** mesurées.**

## Ce que ce rapport remplace

Deux états antérieurs, tous deux insuffisants.

**Le commit `6d125775`** annonçait `67,5 % → 69,0 %` sur n = 200, catalogue **synthétique**,
**sans aucun test statistique** — 1,5 point d'écart quand l'erreur type en vaut 3,3.

**La première version de ce rapport** (même journée) mesurait sur le catalogue servi et
concluait par des tests appariés, mais ne comparait que deux bras. Elle notait la
troncature comme une réserve sans la chiffrer, et créditait donc l'EIG d'un gain dont ce
document montre qu'il ne lui revient pas. La réserve était juste ; il fallait la mesurer.

## Protocole

**Substrat** : le catalogue servi, par le chemin de production —
`sql_repository.get_catalog_by_type(media_type, limit=2000)` — tranché par les
`AKINETIX_DIFFICULTY_RANK` réels. **Toutes les lignes publiées ici ont `source = sql`**,
vérifié ligne par ligne (voir « Un incident » plus bas).

**Trois bras**, joués sur **les mêmes cibles et les mêmes graines d'oracle**, dans une
seule boucle :

| Bras | Critère | Pool scoré |
|---|---|---|
| `legacy` | équilibre du partage `1 − \|p_oui − 0,5\|·2` | **200 premiers attributs** |
| `full` | le **même** critère | **tout le pool** |
| `eig` | gain d'information attendu (en service) | tout le pool |

`full` est le témoin : il isole ce qui revient au critère de ce qui revient à la
troncature.

**Tests** : McNemar exact sur les réussites appariées, Wilcoxon signé sur les tours, IC à
95 % sur la différence appariée. **n = 300 parties par cellule.**

**Oracles** : `truthful` répond selon le catalogue, sans bruit — mal spécifié vis-à-vis du
moteur, qui suppose 10 % d'erreur. `noisy` applique exactement le bruit 0,9/0,1 que le
moteur suppose : le moteur y corrige sa propre copie, **borne haute**. `dk` est la part de
questions auxquelles le joueur répond « je ne sais pas ».

## Le gain est réel — et c'est la troncature

| Difficulté | Pool | legacy | full | eig | legacy vs eig | **full vs eig** |
|---|---|---|---|---|---|---|
| Easy `truthful` | 150 / 347 | 100 % — 8,71 t | 100 % — 8,82 t | 100 % — 8,95 t | p = 1 ; −0,24 t | p = 1 ; **−0,13 t** |
| Normal `truthful` | 500 / 504 | 99,0 % — 11,56 t | 100 % — 10,80 t | 100 % — 10,89 t | p = 0,25 ; +0,68 t | p = 1 ; **−0,09 t** |
| Hard `truthful` | 1200 / 605 | 97,0 % — 14,55 t | 100 % — 12,16 t | 100 % — 12,23 t | p = 0,0039 ; +2,32 t | p = 1 ; **−0,07 t** |
| Impossible `truthful` | 2000 / 688 | 93,7 % — 17,09 t | 100 % — 13,08 t | 100 % — 13,30 t | p = 3,8·10⁻⁶ ; +3,79 t | p = 1 ; **−0,22 t** |
| Easy `noisy` | 150 / 347 | 89,7 % — 12,86 t | 92,0 % — 12,63 t | 88,0 % — 12,01 t | p = 0,58 ; +0,85 t | p = 0,11 ; **+0,62 t** |
| Normal `noisy` | 500 / 504 | 79,3 % — 16,80 t | 90,7 % — 14,94 t | 87,0 % — 15,44 t | p = 0,0076 ; +1,36 t | p = 0,14 ; **−0,50 t** |
| Hard `noisy` | 1200 / 605 | 67,7 % — 19,13 t | 82,0 % — 17,77 t | 82,7 % — 17,31 t | p = 8,6·10⁻⁶ ; +1,82 t | p = 0,90 ; **+0,46 t** |
| Impossible `noisy` | 2000 / 688 | 55,3 % — 21,52 t | 76,7 % — 18,88 t | 73,3 % — 18,58 t | p = 6,9·10⁻⁷ ; +2,94 t | p = 0,33 ; **+0,30 t** |

_Pool = œuvres / attributs distincts. Δ tours positif = l'EIG devine plus vite._

Lire la dernière colonne : **`full` et `eig` ne se distinguent nulle part.** Six p-valeurs
sur huit dépassent 0,3, dont quatre valent exactement 1 (zéro paire discordante : les deux
bras gagnent et perdent **exactement les mêmes parties**).

L'écart `legacy` − `eig` suit en revanche la fraction du pool que la troncature masquait :
elle en cachait 42 % à Easy, 60 % à Normal, 67 % à Hard, **71 % à Impossible** — et l'écart
va de −0,24 tour à +3,79.

## Trois graines, pour écarter l'artefact

À Normal, chaque cellule rejouée sur les graines 42, 43 et 44 :

| Oracle | legacy vs eig (moyenne, min, max) | **full vs eig** |
|---|---|---|
| `truthful` dk 0 | +0,47 t [+0,27 ; +0,68] | −0,09 t [−0,14 ; −0,05] |
| `truthful` dk 0,2 | +1,65 t [+1,34 ; +1,82] | −0,17 t [−0,27 ; −0,12] |
| `noisy` dk 0 | +1,33 t [+1,26 ; +1,37] | +0,02 t [−0,50 ; +0,39] |
| `noisy` dk 0,2 | +1,12 t [+0,93 ; +1,35] | −0,02 t [−0,18 ; +0,24] |

L'écart `legacy` − `eig` est stable d'une graine à l'autre. Celui de `full` − `eig` **change
de signe** selon la graine — sous `noisy` dk 0, `full` mène 90,7 % contre 87,0 % en s42, et
**perd** 85,0 % contre 89,0 % en s43. C'est la signature du bruit, pas d'un effet.

## Le témoin qui ne devait rien à personne : Game

Le catalogue **Game** n'expose que **37 attributs distincts** pour 500 œuvres — **moins que
le plafond de 200**. La troncature n'y opère donc **pas du tout**, et les trois bras y sont
strictement le même algorithme sur le même pool :

| Catalogue | Pool | legacy | full | eig | legacy vs eig | full vs eig |
|---|---|---|---|---|---|---|
| Game `truthful` | 500 / **37** | 47,0 % — 23,20 t | 47,0 % — 23,20 t | 47,0 % — 23,20 t | p = 1 ; +0,00 t | p = 1 (b10 = b01 = 0) |
| Game `noisy` | 500 / 37 | 27,7 % — 24,21 t | 27,7 % — 24,21 t | 28,7 % — 24,29 t | p = 0,75 | p = 0,75 |
| Manga `truthful` | 500 / 328 | 99,7 % — 11,30 t | 100 % — 10,89 t | 100 % — 11,00 t | p = 1 ; +0,30 t | p = 1 |
| Manga `noisy` | 500 / 328 | 82,7 % — 15,88 t | 86,7 % — 15,46 t | 85,0 % — 15,41 t | p = 0,48 | p = 0,58 |
| **Movie** `truthful` | 500 / **2672** | 75,0 % — 19,07 t | 100 % — 11,40 t | 100 % — 11,39 t | **p = 5,3·10⁻²³ ; +7,68 t** | p = 1 ; **+0,01 t** |
| **Movie** `noisy` | 500 / 2672 | 51,7 % — 21,60 t | 76,0 % — 16,63 t | 79,0 % — 16,47 t | **p = 3,5·10⁻¹⁴** | p = 0,36 |

Sur Game `truthful`, les trois politiques rendent **le même chiffre à la deuxième décimale**.
Ce n'est pas une coïncidence statistique : quand le pool tient sous le plafond, les trois
bras posent les mêmes questions.

**Movie est l'autre extrémité, et le verdict y est encore plus net.** Avec 2672 attributs,
l'ancienne heuristique n'en voyait que **7,5 %** : la troncature lui coûte **25 points de
réussite et 7,68 tours**. Et sur ce même catalogue, `full` et `eig` diffèrent de **+0,01
tour** — soit rien, avec zéro paire discordante. Le gain suit la fraction du pool masquée, du
catalogue le plus pauvre au plus riche ; le critère reste neutre partout.

## L'écart grandit avec l'ignorance du joueur

À Normal, contre `legacy` (grille complète, n = 300) :

| Oracle | legacy | eig | McNemar |
|---|---|---|---|
| `truthful` dk 0 → 0,3 | 99,0 % → 94,3 % | **100 % à chaque taux** | 0,25 → 1,5·10⁻⁵ |
| `noisy` dk 0 → 0,3 | 79,3 % → 58,0 % | 87,0 % → 71,0 % | 0,0076 → 0,0002 |

Plus le joueur hésite, moins il reste de questions utiles, et plus il coûte cher d'en
ignorer 60 %. Là encore, le mérite revient au pool, pas au critère.

## Le plafond exact du catalogue, qui ne doit rien à l'algorithme

Deux œuvres portant **exactement le même ensemble d'attributs** sont indistinguables par
n'importe quelle suite de questions. Face à un groupe de k œuvres à signature identique, le
moteur en désigne une et a une chance sur k. Le taux de réussite est donc borné, exactement,
par `signatures distinctes / N`. Ce n'est ni une estimation ni une borne empirique : c'est
une **propriété du catalogue**, indépendante de la politique et du bruit.

| Catalogue | œuvres | attributs | signatures | **plafond** |
|---|---|---|---|---|
| Anime / Impossible | 2000 | 688 | 2000 | 100 % |
| Manga / Impossible | 1999 | 395 | 1962 | 98,1 % |
| Movie / Impossible | 1511 | 6436 | 1510 | 99,9 % |
| **Game / Normal** | 500 | **37** | **238** | **47,6 %** |

Le banc mesurait **47,0 %** sur Game contre un oracle **parfait** : le moteur y était déjà à
la borne, il ne perdait **rien** à l'algorithme. Quatorze jeux partagent les trois mêmes
attributs (BioShock Infinite, Uncharted 4, Watch Dogs, Dead Space 2…). Réduire la tranche
n'y change presque rien — 150 œuvres plafonnent encore à 56,0 %, et il faut descendre à
**40** pour atteindre 90 %.

> **Suite du 2026-08-10 — le problème de données en était un d'accès.** Le moteur cherchait
> les thèmes sous `metadata.themes` ; le catalogue de jeux les porte **à la racine**, sur
> 498 fiches sur 500. En lisant les deux emplacements, et en ajoutant les familles de
> plateformes, le pool de Game passe de **37 à 63 attributs** et son plafond de **47,6 % à
> 93,6 %**. Mesuré au banc à configuration identique : **47,0 % → 94,7 %** sous oracle
> véridique (23,2 → 13,5 questions) et **28,7 % → 72,7 %** sous oracle bruité. Les lignes
> Game des deux tableaux ci-dessus sont donc **périmées** ; celles d'Anime, Manga et Movie
> restent valides.
>
> Trois autres axes ont été tirés des mêmes fiches — source d'adaptation, format, longueur —
> et **n'ont rien changé de mesurable** sur Anime ni Movie, déjà à 100 %. On n'ajoute pas
> d'information à qui n'en manque pas.

Ce que ça a changé : le catalogue Game ne comptant que 500 entrées, « Normal », « Difficile »
et « Impossible » servaient **exactement le même pool**. Akinetix a désormais sa propre table
de tranches pour Game (40 / 75 / 150 / 500) — le curseur a un effet réel et « Facile » est
gagnable. Le rang partagé par les cinq autres jeux n'est pas touché. **Ce n'est pas un
correctif de fond** : la vraie limite est que Game n'a presque pas d'attributs.

## Comment le moteur perd — et ce que la correction a rapporté

Sous l'oracle bruité, deux modes d'échec, qui n'appellent pas le même correctif :

| | gagnée | **nom faux** | épuisement des 25 tours |
|---|---|---|---|
| Normal `noisy` dk 0 | 87,0 % | **7,7 %** | 5,3 % |
| Normal `noisy` dk 0,2 | 77,0 % | **9,0 %** | 14,0 % |
| Impossible `noisy` dk 0 | 73,3 % | **9,7 %** | 17,0 % |
| Impossible `noisy` dk 0,2 | 63,7 % | 5,7 % | **30,7 %** |

Aucun des deux n'est un problème de **choix de question** : la sélection n'est plus le
facteur limitant. Une partie sur dix se terminait sur un nom **faux**, prononcé dès l'étape 5
dès que le posterior dépassait 0,8, alors qu'il restait une vingtaine de tours de budget.

**Corrigé, et mesuré** — refuser un titre l'élimine du posterior et relance le questionnement
(jusqu'à `MAX_GUESSES = 3` dans le budget de 25 tours) :

| | sans poursuite | **avec poursuite** | McNemar | `nom faux` |
|---|---|---|---|---|
| Normal `noisy` dk 0 | 87,0 % | **93,7 %** | p = 1,9·10⁻⁶ | 7,7 % → **0 %** |
| Normal `noisy` dk 0,2 | 77,0 % | **83,3 %** | p = 3,8·10⁻⁶ | 9,0 % → **0 %** |
| Impossible `noisy` dk 0 | 73,3 % | **80,0 %** | p = 1,9·10⁻⁶ | 9,7 % → **0 %** |
| Impossible `noisy` dk 0,2 | 63,7 % | 66,3 % | p = 0,0078 | 5,7 % → 0,3 % |

**`b10 = 0` sur les quatre lignes** : la poursuite ne perd aucune partie que l'ancien
comportement gagnait. Le mode « nom faux » est **entièrement absorbé** — converti en
victoires pour l'essentiel, en épuisement de tours pour le reste (17,0 % → 20,0 % à
Impossible). Coût : **+0,37 à +0,53 tour** en moyenne.

## Le seuil de décision était réglé pour un jeu qui n'existe plus

`PROBABILITY_THRESHOLD = 0,8` a été choisi quand une proposition fausse **finissait la
partie**. Depuis que la refuser relance le questionnement, proposer un titre coûte une
proposition sur trois au lieu de tout : l'arbitrage a changé, et le réglage d'avant n'avait
plus de raison d'être optimal.

Balayé sur **12 cellules** (Normal + Impossible × véridique + bruité × 3 graines, n = 300) :

| Seuil | tours vs 0,8 — Normal | tours vs 0,8 — Impossible | réussite | nouveau mode d'échec |
|---|---|---|---|---|
| 0,5 | −1,27 [−1,34 ; −1,15] | −1,01 [−1,18 ; −0,88] | inchangée | `guesses_spent` 1,7 % |
| **0,6** | **−0,79** [−0,86 ; −0,70] | **−0,70** [−0,77 ; −0,66] | inchangée | `guesses_spent` 0,7 % |
| 0,7 | −0,43 | — | inchangée | aucun |

**Retenu : 0,6.** Sous oracle véridique les trois seuils gagnent 100 % des parties et 0,6
devine une demi-question plus tôt ; sous oracle bruité le taux de réussite ne bouge pas.
Descendre à 0,5 gagne encore 0,5 tour mais fait apparaître un mode de défaite qui n'existait
pas — les trois propositions épuisées.

**Ce qui n'a PAS répliqué, et c'est le piège que ce rapport documente depuis le début** : sur
une seule graine, 0,5 semblait gagner **+1,6 point** à Normal dk 0 et **+2,7 points** à
dk 0,2. Sur trois graines, l'écart **change de signe** — s43 donne 93,7 % à 0,5 contre 94,3 %
à 0,8 — et aucune p-valeur n'atteint le seuil à Normal. Le gain en taux de réussite était du
bruit. Ce qui réplique, sans exception sur douze cellules, c'est la **vitesse**.

**Résultat négatif propre** : `MIN_STEPS_BEFORE_GUESS` de 5 → 3 ne déplace **rien** —
résultat identique à la décimale près. Cette constante n'est pas contraignante ; elle reste
à 5, faute de raison de la bouger.

_Réserve de substrat_ : les lignes Impossible de cette confirmation sont tombées sur le
substrat **JSON** (`OperationalError: SSL connection has been closed unexpectedly`, signalé
en direct par le repli bruyant). La comparaison entre bras y reste **interne** — mêmes
cibles, même catalogue — donc valide comme corroboration, mais ce ne sont pas des chiffres de
production. La décision repose sur les lignes Normal, qui sont en SQL.

## Le coût de la bande de variété, mesuré

L'EIG tire au hasard parmi les attributs à `EIG ≥ 0,9 × max`, pour ne pas ouvrir chaque
partie par la même question. Rejouées à `VARIETY_BAND = 1.0` (argmax pur), les mêmes
parties passent de 8,95 à **8,80 tours** à Easy : la bande coûte **+0,15 tour**
[+0,03 ; +0,27], p = 0,014. À Normal elle ne coûte plus rien de mesurable (+0,09 t,
p = 0,17). **C'est un prix assumé, et il se paie là où le pool est petit** — c'est aussi ce
qui explique l'essentiel du −0,13 tour de `full` sur `eig` à Easy.

## Un incident, et ce qu'il dit du banc

Trois bancs lancés en parallèle ont saturé la base : deux lignes (Impossible) sont
**silencieusement** passées sur le substrat JSON, dont les attributs diffèrent — `micro_tags`
y est plein, il est vide côté SQL. Leurs chiffres n'étaient comparables à rien
(Impossible `truthful` legacy y donnait 86,3 % contre 93,7 % en SQL).

Seul le champ `source`, enregistré dans la sortie JSON, l'a révélé. Les deux lignes ont été
**rejouées sur SQL** et ce sont celles publiées ici ; la consolidation **rejette** toute
ligne non-SQL par assertion. Le repli est désormais **bruyant sur stderr**. Un banc qui ne
dit pas d'où vient son catalogue ne mesure rien — et un repli silencieux est un piège même
quand la traçabilité existe.

## Ce que cette mesure ne dit pas

1. **Aucun chiffre ne vient de parties réelles.** 26 `GameplaySession` en base de dev, dont
   **2** en akinetix, toutes deux de juin 2026 — antérieures au changement, portant la trace
   de l'ancienne heuristique (questions `genre:` uniquement plus trois attributs fins, 23 et
   25 tours, deux défaites). Rien n'a été calibré là-dessus.
2. **Le bruit de couverture du catalogue n'est reproduit par aucun régime.** Le joueur
   répond sur l'œuvre qu'il a en tête, pas sur sa fiche AniList : répondre OUI à un tag
   qu'AniList n'a pas saisi fait **pénaliser la bonne cible**. Ce bruit est **asymétrique**,
   les deux régimes testés sont symétriques ou nuls.
3. **Les taux d'ignorance sont une grille déclarée, pas une mesure.** L'ignorance réelle
   dépend de l'espace de noms — un joueur connaît le genre, rarement le studio — ce que la
   grille traite uniformément.
4. **La cible est toujours dans le pool.** Elle est tirée parmi les œuvres que le moteur
   retient ; un joueur pensant à une œuvre hors tranche perd avec toutes les politiques.
5. **Une seule graine** hors des cellules de Normal, et **quatre types de média** sur les
   cinq servis (Movie, avec ses 2672 attributs, n'a pas été mesuré).
6. **Absence de preuve n'est pas preuve d'absence.** `full` et `eig` ne se distinguent pas
   à n = 300 ; un écart réel de l'ordre de 0,2 tour resterait sous le seuil de détection.
   Ce qui est établi, c'est qu'il n'y a **pas** d'écart de la taille annoncée.

## Faut-il revenir en arrière ?

**Non**, et pas par attachement au travail fait :

- l'EIG **n'est jamais pire** — sur les 24 comparaisons, aucune ne le met en défaut de
  façon significative ;
- il coûte **O(1) par attribut** après agrégation, donc scorer tout le pool reste tenable
  là où le critère d'équilibre demandait le même parcours ;
- il repose sur le **modèle de vraisemblance que le moteur utilise déjà** pour mettre à jour
  son posterior, là où `1 − |p_oui − 0,5|·2` est une heuristique sans justification ;
- et il porte un paramètre que l'équilibre ne sait pas exprimer : la **répondabilité**
  (cf. `expected_information_gain(..., p_answer=)`), seule voie mesurée pour pénaliser une
  question que le joueur ne saura pas trancher.

Ce qui doit changer, c'est **le récit**, pas le code. Le mérite du 2026-08-06 est d'avoir
supprimé une troncature à 200 attributs — un défaut d'implémentation, pas un progrès
algorithmique.

## Reproduire

> **`@0.8` n'est pas décoratif.** Toutes les tables de comparaison des politiques ci-dessus
> ont été mesurées quand `PROBABILITY_THRESHOLD` valait **0,8**. Il vaut **0,6** depuis la
> section « Le seuil de décision » : sans le suffixe, les commandes tournent sur le nouveau
> réglage et ne redonnent pas ces chiffres. C'est justement à quoi servent les bras.

```bash
python scripts/benchmark/akinetix_eig/bench.py --sweep \
    --difficulties Easy Normal Hard Impossible --regimes truthful noisy \
    --dont-know-grid 0 --arms legacy@0.8 full@0.8 eig@0.8 --games 300 --seeds 42 \
    --json diff.json

python scripts/benchmark/akinetix_eig/bench.py --sweep --difficulties Normal \
    --regimes truthful noisy --dont-know-grid 0 0.2 --arms legacy@0.8 full@0.8 eig@0.8 \
    --games 300 --seeds 42 43 44 --json seeds.json

python scripts/benchmark/akinetix_eig/bench.py --sweep --media-types Game Manga Movie \
    --difficulties Normal --regimes truthful noisy --dont-know-grid 0 \
    --arms legacy@0.8 full@0.8 eig@0.8 --games 300 --seeds 42 --json media.json

# Effet de la poursuite, et balayage du seuil qu'elle a rendu obsolète.
python scripts/benchmark/akinetix_eig/bench.py --sweep --difficulties Normal Impossible \
    --regimes noisy --dont-know-grid 0 0.2 --arms "eig@0.8" "eig+resume@0.8" \
    --games 300 --seeds 42 --json resume.json

python scripts/benchmark/akinetix_eig/bench.py --sweep --difficulties Normal Impossible \
    --regimes truthful noisy --dont-know-grid 0 \
    --arms "eig+resume@0.5" "eig+resume@0.6" "eig+resume@0.8" \
    --games 300 --seeds 42 43 44 --json threshold.json

# Plafond exact du catalogue : ni algorithme ni bruit n'y entrent.
python scripts/benchmark/akinetix_eig/ceiling.py \
    --media-types Anime Manga Movie Game --show-collisions
```

Un **bras** est une politique de question *et* un réglage d'arrêt :
`<politique>[+resume][@seuil][:min_questions]`. Le **dernier** bras de la liste
est le candidat, tous les autres lui sont comparés. `eig eig+resume` mesure la
poursuite après une proposition refusée ; `eig+resume@0.8 eig+resume@0.6` balaye
le seuil de décision.

Ne pas lancer plusieurs bancs en parallèle : ils se disputent la base et provoquent le
repli JSON décrit plus haut. Vérifier `source` dans la sortie avant de publier un chiffre.

Le banc est stochastique et reste hors CI ; ses fonctions pures sont testées dans
`tests/benchmark/test_akinetix_eig_bench.py` (25 tests), dont une preuve que la mémoïsation
utilisée pour tenir la grille ne déplace **aucun** tour, et une preuve que la troncature
seule peut masquer la meilleure question.
