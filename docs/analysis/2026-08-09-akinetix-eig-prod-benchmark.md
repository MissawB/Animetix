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
significative, dans aucune des dix-huit cellules mesurées.**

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

| Catalogue | Pool | legacy | full | eig | full vs eig |
|---|---|---|---|---|---|
| Game `truthful` | 500 / **37** | 47,0 % — 23,20 t | 47,0 % — 23,20 t | 47,0 % — 23,20 t | p = 1 (b10 = b01 = 0) |
| Game `noisy` | 500 / 37 | 27,7 % — 24,21 t | 27,7 % — 24,21 t | 28,7 % — 24,29 t | p = 0,75 |
| Manga `truthful` | 500 / 328 | 99,7 % — 11,30 t | 100 % — 10,89 t | 100 % — 11,00 t | p = 1 |
| Manga `noisy` | 500 / 328 | 82,7 % — 15,88 t | 86,7 % — 15,46 t | 85,0 % — 15,41 t | p = 0,58 |

Sur Game `truthful`, les trois politiques rendent **le même chiffre à la deuxième décimale**.
Ce n'est pas une coïncidence statistique : quand le pool tient sous le plafond, les trois
bras posent les mêmes questions.

## L'écart grandit avec l'ignorance du joueur

À Normal, contre `legacy` (grille complète, n = 300) :

| Oracle | legacy | eig | McNemar |
|---|---|---|---|
| `truthful` dk 0 → 0,3 | 99,0 % → 94,3 % | **100 % à chaque taux** | 0,25 → 1,5·10⁻⁵ |
| `noisy` dk 0 → 0,3 | 79,3 % → 58,0 % | 87,0 % → 71,0 % | 0,0076 → 0,0002 |

Plus le joueur hésite, moins il reste de questions utiles, et plus il coûte cher d'en
ignorer 60 %. Là encore, le mérite revient au pool, pas au critère.

## Comment le moteur perd, et ce que ça a changé

Sous l'oracle bruité, l'EIG ne gagne que 73 à 87 %. Décomposition des défaites :

| | gagnée | **devinette confiante et fausse** | épuisement des 25 tours |
|---|---|---|---|
| Normal `noisy` dk 0 | 86,5 % | **8,0 %** | 5,5 % |
| Normal `noisy` dk 0,2 | 79,0 % | **9,5 %** | 11,5 % |
| Impossible `noisy` dk 0 | 74,7 % | **10,0 %** | 15,3 % |
| Impossible `noisy` dk 0,2 | 66,0 % | 4,7 % | **29,3 %** |

Aucun de ces deux modes d'échec n'est un problème de **choix de question** : la sélection
n'est plus le facteur limitant. Une partie sur dix se terminait sur un nom **faux**,
prononcé dès l'étape 5 dès que le posterior dépassait 0,8, alors qu'il restait une
vingtaine de tours. **Corrigé** : refuser un titre l'élimine du posterior et relance le
questionnement (jusqu'à `MAX_GUESSES = 3` dans le budget de 25 tours).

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

- l'EIG **n'est jamais pire** — sur les dix-huit cellules, aucune ne le met en défaut de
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

```bash
python scripts/benchmark/akinetix_eig/bench.py --sweep \
    --difficulties Easy Normal Hard Impossible --regimes truthful noisy \
    --dont-know-grid 0 --policies legacy full eig --games 300 --seeds 42 --json diff.json

python scripts/benchmark/akinetix_eig/bench.py --sweep --difficulties Normal \
    --regimes truthful noisy --dont-know-grid 0 0.2 --policies legacy full eig \
    --games 300 --seeds 42 43 44 --json seeds.json

python scripts/benchmark/akinetix_eig/bench.py --sweep --media-types Game Manga \
    --difficulties Normal --regimes truthful noisy --dont-know-grid 0 \
    --policies legacy full eig --games 300 --seeds 42 --json media.json
```

Ne pas lancer plusieurs bancs en parallèle : ils se disputent la base et provoquent le
repli JSON décrit plus haut. Vérifier `source` dans la sortie avant de publier un chiffre.

Le banc est stochastique et reste hors CI ; ses fonctions pures sont testées dans
`tests/benchmark/test_akinetix_eig_bench.py` (25 tests), dont une preuve que la mémoïsation
utilisée pour tenir la grille ne déplace **aucun** tour, et une preuve que la troncature
seule peut masquer la meilleure question.
