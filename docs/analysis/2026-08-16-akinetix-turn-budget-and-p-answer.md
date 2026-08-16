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
