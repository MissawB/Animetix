# Akinetix — ce qui limite vraiment le jeu : le budget de tours, pas la question

**2026-08-16.** Outils : [`turn_budget.py`](../../scripts/benchmark/akinetix_eig/turn_budget.py)
(borne rejouable), [`bench.py --oracle-grid`](../../scripts/benchmark/akinetix_eig/bench.py)
(joueur à ignorance par espace de noms), politique `known` dans
[`policies.py`](../../scripts/benchmark/akinetix_eig/policies.py).
Fait suite à [`2026-08-16-akinetix-fine-attributes-refutation.md`](2026-08-16-akinetix-fine-attributes-refutation.md),
qui a montré que l'espace d'attributs n'est plus le facteur limitant.

## Le résultat, en une phrase

À Impossible sous bruit, le jeu perd ses parties **par épuisement du budget de
questions**, et ce budget est trop court d'une manière qui se calcule
exactement : il faut au minimum **25,8 tours**, `MAX_STEPS_TOTAL` en vaut **25**.
Brancher `p_answer` — le seul levier qui récupérerait des tours sans allonger la
partie — **ne rapporte rien**, y compris quand le moteur connaît parfaitement le
joueur, et **coûte des parties** dès que sa grille est fausse.

## Comment les parties se perdent

Banc, `eig+resume`, oracle bruité dk 0,2, n = 200 :

| Catalogue | réussite | `turns_spent` | `wrong_guess` | `guesses_spent` |
|---|---|---|---|---|
| Manga/Impossible | 55,5 % | **44,0 %** | 0 % | 0,5 % |
| Movie/Impossible | 59,0 % | **40,5 %** | 0 % | 0,5 % |

Le moteur ne se trompe **jamais** : il n'a pas le temps de conclure. Toute
recherche d'un meilleur critère de question part donc du mauvais diagnostic.

## La borne de tours

Trois termes, tous exacts :

- lever un catalogue de N œuvres équiprobables coûte `log2(N)` bits ;
- une réponse oui/non bruitée n'en transporte au mieux que la **capacité** du
  canal (0,9 / 0,1), soit **0,531 bit** ;
- « je ne sais pas » laisse le posterior inchangé, donc son gain vaut
  rigoureusement zéro : un taux d'ignorance q étire le besoin de `1/(1-q)`.

C'est une borne **inférieure**, et généreuse : elle suppose qu'à chaque tour le
moteur dispose d'un attribut dont la masse sature le canal. Le besoin réel est
supérieur.

| Difficulté | œuvres | bits | dk 0 | dk 0,1 | dk 0,2 | dk 0,3 |
|---|---|---|---|---|---|---|
| Easy | 150 | 7,23 | 13,6 | 15,1 | 17,0 | 19,4 |
| Normal | 500 | 8,97 | 16,9 | 18,8 | 21,1 | 24,1 |
| Hard | 1200 | 10,23 | 19,3 | 21,4 | 24,1 | **27,5** |
| Impossible | 2000 | 10,97 | 20,7 | 22,9 | **25,8** | **29,5** |

En gras : au-delà des 25 tours servis. **Hard dès 30 % d'ignorance et Impossible
dès 20 % sont structurellement ingagnables en moyenne** — pas difficiles,
ingagnables. Cela concorde exactement avec les 40-44 % de `turns_spent` mesurés,
et avec les ~10,5 tours observés à Normal sous oracle véridique (où une réponse
vaut 1 bit plein, d'où un minimum de 8,97).

## `p_answer` : exact, et inutilisable

`expected_information_gain` accepte un `p_answer` depuis le 2026-08-10. Sa
docstring pose la condition qui le rend utile : un `p_answer` **identique** pour
tous les attributs multiplie tous les scores par la même constante et ne change
**aucun** choix. Il ne sert que s'il varie par espace de noms.

Il manquait donc les deux moitiés du dispositif, livrées ici : un joueur simulé
dont l'ignorance dépend de ce qu'on lui demande (`--oracle-grid`), et une
politique qui en tient compte (`known`). **`known` vit dans le banc, pas dans le
moteur** : on mesure avant de servir.

### Trois réalités de joueur

- `matched` — le joueur se comporte exactement comme le moteur le suppose.
  Circuit fermé, donc **borne haute** : à ne jamais lire comme un gain attendu.
- `flat` — ignorance uniforme à 20 %. La grille du moteur est donc **fausse**
  (il croit le studio ignoré à 65 %).
- `inverted` — les rangs sont retournés, à distribution de taux conservée. Pire
  cas, qui borne le risque.

### La mesure

Bras appariés `eig+resume` (servi) contre `known+resume`, mêmes cibles et mêmes
graines, n = 200 par cellule, oracle bruité dk 0,2, Impossible.

| Réalité | Catalogue | `eig` | `known` | McNemar | tours |
|---|---|---|---|---|---|
| matched | Manga | 61,0 % | 63,5 % | p = 0,61 | +0,30 [−0,42, +1,02] |
| matched | Movie | 59,5 % | 58,5 % | p = 0,90 | −0,27 [−0,96, +0,43] |
| flat | Manga | 55,5 % | 59,0 % | p = 0,42 | +0,27 [−0,27, +0,80] |
| flat | Movie | 59,0 % | **51,0 %** | p = 0,068 | **−0,87 [−1,53, −0,21]** |
| inverted | Manga | 58,5 % | 52,0 % | p = 0,12 | −0,35 [−0,92, +0,21] |
| inverted | Movie | 44,0 % | 42,5 % | p = 0,82 | −0,09 [−0,61, +0,44] |

**Aucune des six cellules n'est significative**, et la seule qui s'en approche
joue **contre** `known` : sur Movie/flat il perd 8 points, son intervalle sur les
tours **exclut zéro** — il est mesurablement plus lent — et son `turns_spent`
monte de 40,5 % à 49,0 %. Moyenne des six écarts : **−1,8 point**.

### Pourquoi ça ne marche pas

Le troc est à peu près neutre par construction. Pondérer par la répondabilité
déplace le choix vers des attributs dont l'EIG **brut** est plus faible : le
studio partage le catalogue très finement, donc il est très informatif *quand*
il obtient une réponse. Ce qu'on gagne en taux de réponse, on le perd en
information par réponse.

Surtout, le levier ne touche pas la contrainte : `turns_spent` reste entre 36 %
et 57,5 % dans les six cellules. On réarrange l'ordre des questions dans un
budget qui, lui, ne suffit pas.

## Ce qu'il faut en conclure

**Ne pas brancher `p_answer` dans le moteur.** Le paramètre est mathématiquement
exact ; c'est la grille qu'il exige qui n'existe pas. Elle ne peut pas être
mesurée aujourd'hui — la télémétrie posée le 2026-08-10 compte **deux parties**
en deux mois — et une grille approximative coûte plus qu'elle ne rapporte. Le
dispositif de mesure reste en place pour le jour où la télémétrie dira quelque
chose.

**Le seul levier qui reste est le budget**, et c'est un arbitrage produit, pas
technique : rendre `MAX_STEPS_TOTAL` fonction de la taille du vivier
rendrait Hard et Impossible gagnables, au prix de parties plus longues (il
faudrait ~30 tours à Impossible sous dk 0,2). L'alternative est d'assumer que
ces modes se perdent — ce qui est défendable, mais devrait alors être un choix
explicite plutôt qu'un effet de bord d'une constante.

## Le budget a été allongé, et c'est le seul gain significatif de ce chantier

**Décision du 2026-08-16.** Le budget suit désormais la taille du vivier —
**Easy 25, Normal 26, Hard 30, Impossible 32** — calculé par
[`akinetix/budget.py`](../../backend/core/domain/services/akinetix/budget.py)
comme `round(borne_dk0,2 × 1,25)`, avec un plancher aux 25 tours historiques
pour qu'aucun mode ne régresse. Il est figé **au démarrage, dans l'état de
partie** : le pool peut être re-dérivé d'un catalogue rechargé, et un budget qui
bougerait en cours de route changerait la longueur d'une partie sans que le
joueur y soit pour quoi que ce soit.

Il n'est **pas** indexé sur le nom de la difficulté. Le moteur reçoit un
catalogue déjà tranché et ne connaît pas ce nom ; surtout, la difficulté réelle
d'une partie est le nombre d'œuvres à départager. Conséquence voulue : les six
jeux qui partagent `AKINETIX_DIFFICULTY_RANK` en héritent sans modification, et
le catalogue Game — 500 entrées à ses quatre réglages — reçoit le même budget
partout, puisque c'est le même problème.

### Ce que ça rapporte

Banc apparié, mêmes cibles et mêmes graines, seul le budget varie (bras
`eig+resume!25` contre `eig+resume`), oracle bruité dk 0,2, n = 200.

| Catalogue | budget | 25 tours | nouveau | gain | McNemar | discordances |
|---|---|---|---|---|---|---|
| Manga/Hard | 30 | 74,5 % | **83,5 %** | +9,0 pts | p = 4,0e-05 | 19 gagnées / 1 perdue |
| Movie/Hard | 30 | 61,5 % | **68,0 %** | +6,5 pts | p = 2,4e-04 | 13 / 0 |
| Manga/Impossible | 32 | 55,5 % | **64,5 %** | +9,0 pts | p = 2,8e-04 | 21 / 3 |
| Movie/Impossible | 32 | 59,0 % | **68,5 %** | +9,5 pts | p = 6,6e-05 | 21 / 2 |

**Les quatre cellules sont significatives**, ce qu'aucune mesure de ce chantier
n'avait obtenu jusque-là — ni les attributs dérivés, ni `p_answer`. Et les
discordances sont massivement asymétriques : 74 parties basculent en victoire
contre 6 en défaite. Le changement ne reprend presque rien de ce qui marchait.

Le mécanisme est bien celui qui avait été diagnostiqué. `turns_spent` recule
partout : 25,5 % → 16,5 % (Manga/Hard), 38,5 % → 32,0 % (Movie/Hard),
44,0 % → 35,0 % (Manga/Impossible), 40,5 % → 31,0 % (Movie/Impossible). Ce sont
des budgets épuisés qui deviennent des victoires.

### Ce que ça coûte, et ce que ça ne règle pas

**Les parties s'allongent, et c'est mesuré** : +1,50 tour à Manga/Hard, +2,44 à
Movie/Hard, +3,44 à Manga/Impossible, +2,98 à Movie/Impossible. C'est le prix
assumé de l'arbitrage — le joueur répond à plus de questions.

**Le gain n'est pas saturé.** Même avec 32 tours, `turns_spent` reste à 31-35 %
à Impossible : une partie sur trois y meurt encore de son budget. C'est
cohérent avec le statut de la borne, qui suppose une question parfaite à chaque
tour et sous-estime donc le besoin réel. Une marge plus large gagnerait encore
des parties, au prix de parties encore plus longues. La marge de 1,25 est un
**choix**, pas un optimum mesuré : le point d'équilibre entre réussite et
longueur n'a pas été cherché.

### Réserve

Substrat JSON, comme le reste de ce rapport, et une seule graine par cellule.
La significativité vient de l'appariement (McNemar sur des discordances de 13 à
21 paires), pas de la taille d'échantillon ; l'ampleur exacte du gain, elle,
reste à ±quelques points.

## Réserves

**Puissance.** n = 200 et une seule graine par cellule : l'erreur type sur une
différence appariée vaut ~4 points. Ces mesures excluent un gain de 8 points,
pas un gain de 2 à 3. La conclusion ne repose pas sur la puissance mais sur la
structure : le cas le plus favorable **possible** (`matched`, circuit fermé) ne
montre rien, et les deux cas réalistes penchent négatif.

**Grille déclarée.** `DEFAULT_ANSWER_RATES` encode un jugement — on connaît le
genre de l'œuvre à laquelle on pense, rarement son studio — et non une mesure.
C'est écrit dans le code, et c'est précisément pourquoi le régime `inverted`
existe.

**Substrat JSON**, le chemin SQL étant indisponible ici (`BRAIN_API_URL` non
configurée fait échouer `get_container()`). Les taux de réussite ne sont donc
pas comparables à ceux du rapport du 2026-08-09. Les comparaisons `eig` vs
`known`, elles, sont appariées **à l'intérieur** de chaque cellule et ne
souffrent pas de ce choix. La borne de tours, elle, ne dépend d'aucun substrat.

**Une seule difficulté mesurée.** Impossible, parce que c'est là que la borne
mord. À Normal le budget suffit déjà (21,1 tours requis pour 25 disponibles) et
`p_answer` n'y aurait, au mieux, rien de plus à récupérer.
