# Akinetix — la sélection EIG mesurée sur le catalogue servi

**2026-08-09.** Banc : [`scripts/benchmark/akinetix_eig/`](../../scripts/benchmark/akinetix_eig/).
Protocole : [`docs/specs/2026-08-09-akinetix-eig-prod-benchmark-design.md`](../specs/2026-08-09-akinetix-eig-prod-benchmark-design.md).
Chiffres bruts : [`2026-08-09-akinetix-eig-prod-benchmark.json`](2026-08-09-akinetix-eig-prod-benchmark.json).

## Ce que ce rapport remplace

La sélection par gain d'information attendu est en service depuis le 2026-08-06. Les seuls
chiffres qui l'accompagnaient vivaient dans un message de commit (`6d125775`) : `18.5 → 18.1`
tours et `67.5 % → 69.0 %` de réussite, sur n = 200, **catalogue synthétique**, **sans aucun
test statistique**. L'erreur type d'une proportion voisine de 0,68 sur n = 200 vaut ≈ 3,3
points ; l'écart annoncé en faisait 1,5. **Ce gain n'était pas établi.**

Il l'est maintenant, et il est plus grand que ce que le banc synthétique laissait voir.

## Protocole

**Substrat** : le catalogue que le endpoint sert, par le chemin de production —
`sql_repository.get_catalog_by_type("Anime", limit=2000)` — tranché par les
`AKINETIX_DIFFICULTY_RANK` réels. Les deux substrats ne sont pas interchangeables :
`micro_tags` est **vide côté SQL** et plein côté JSON, donc `_item_tags` ne reçoit en
production que les `tags` AniList. Toutes les lignes ci-dessous sont `source = sql`.

**Appariement** : chaque partie est jouée par **les deux politiques**, sur la même cible et
la même graine d'oracle, dans une seule boucle. L'ancien banc lançait deux passes séparées
et comptait sur une consommation identique du RNG pour que les cibles coïncident.

**Tests** : McNemar exact sur les réussites appariées, Wilcoxon signé sur les tours, IC à
95 % sur la différence appariée de moyenne. n = 300 parties par ligne, graine 42.

**Oracles** : `truthful` répond selon le catalogue, sans bruit — mal spécifié vis-à-vis du
moteur, qui suppose 10 % d'erreur. `noisy` applique exactement le bruit 0,9/0,1 que le
moteur suppose : le moteur y corrige sa propre copie, c'est une **borne haute**, et c'est le
régime de l'ancien banc. `dk` est la part de questions auxquelles le joueur répond « je ne
sais pas ».

## Résultats — par difficulté (oracle sans ignorance)

| Difficulté | Pool | legacy | EIG | McNemar | Δ tours (IC 95 %) |
|---|---|---|---|---|---|
| Easy `truthful` | 150 / 347 | 100 % — 8,71 t | 100 % — 8,95 t | p = 1 | **−0,24** [−0,36 ; −0,12] |
| Normal `truthful` | 500 / 504 | 99,0 % — 11,56 t | **100 %** — 10,89 t | p = 0,25 | +0,68 [+0,33 ; +1,02] |
| Hard `truthful` | 1200 / 605 | 97,0 % — 14,55 t | **100 %** — 12,23 t | p = 0,0039 | +2,32 [+1,79 ; +2,85] |
| Impossible `truthful` | 2000 / 688 | 93,7 % — 17,09 t | **100 %** — 13,30 t | p = 3,8·10⁻⁶ | +3,79 [+3,20 ; +4,38] |
| Easy `noisy` | 150 / 347 | 89,7 % — 12,86 t | 88,0 % — 12,01 t | p = 0,58 | +0,85 [+0,31 ; +1,39] |
| Normal `noisy` | 500 / 504 | 79,3 % — 16,80 t | 87,0 % — 15,44 t | p = 0,0076 | +1,36 [+0,71 ; +2,01] |
| Hard `noisy` | 1200 / 605 | 67,7 % — 19,13 t | 82,7 % — 17,31 t | p = 8,6·10⁻⁶ | +1,82 [+1,07 ; +2,57] |
| Impossible `noisy` | 2000 / 688 | 55,3 % — 21,52 t | 73,3 % — 18,58 t | p = 6,9·10⁻⁷ | +2,94 [+2,27 ; +3,61] |

_Pool = œuvres / attributs distincts. Δ tours positif = l'EIG devine plus vite._

**Sous l'oracle véridique, l'EIG gagne 100 % des parties à toutes les difficultés**, là où
l'ancienne heuristique tombe à 93,7 % sur le catalogue entier. Et sur les quatre lignes
`truthful`, **b10 = 0** : l'EIG ne perd **aucune** partie que l'ancienne gagnait. Sous
`noisy` l'EIG perd bien quelques parties que l'ancienne remportait (b10 entre 28 et 32),
mais en gagne deux à trois fois plus (b01 entre 73 et 86 à Hard et Impossible).

## Résultats — grille d'ignorance du joueur (Normal, 500 œuvres)

| Oracle | legacy | EIG | McNemar | Δ tours (IC 95 %) |
|---|---|---|---|---|
| `truthful` dk 0 | 99,0 % — 11,56 t | 100 % — 10,89 t | p = 0,25 | +0,68 [+0,33 ; +1,02] |
| `truthful` dk 0,1 | 98,7 % — 13,17 t | 100 % — 12,12 t | p = 0,125 | +1,05 [+0,63 ; +1,48] |
| `truthful` dk 0,2 | 97,3 % — 15,55 t | 100 % — 13,77 t | p = 0,0078 | +1,78 [+1,29 ; +2,28] |
| `truthful` dk 0,3 | 94,3 % — 17,82 t | 100 % — 15,79 t | p = 1,5·10⁻⁵ | +2,04 [+1,55 ; +2,53] |
| `noisy` dk 0 | 79,3 % — 16,80 t | 87,0 % — 15,44 t | p = 0,0076 | +1,36 [+0,71 ; +2,01] |
| `noisy` dk 0,1 | 77,0 % — 18,39 t | 83,0 % — 17,15 t | p = 0,036 | +1,25 [+0,60 ; +1,90] |
| `noisy` dk 0,2 | 67,0 % — 19,42 t | 77,0 % — 18,35 t | p = 0,0026 | +1,07 [+0,41 ; +1,72] |
| `noisy` dk 0,3 | 58,0 % — 21,24 t | 71,0 % — 19,84 t | p = 0,0002 | +1,40 [+0,80 ; +1,99] |

**L'écart grandit avec l'ignorance du joueur.** Plus le joueur répond « je ne sais pas »,
plus chaque question qui compte doit être bien choisie — et plus l'ancienne heuristique
décroche : de 99,0 % à 94,3 % en `truthful`, de 79,3 % à 58,0 % en `noisy`, quand l'EIG
tient 100 % / 71 %.

## Le résultat qui va contre l'EIG

**À Easy, sous l'oracle véridique, l'EIG est plus lent** : 8,95 tours contre 8,71,
soit −0,24 tour [−0,36 ; −0,12], Wilcoxon p = 9,9·10⁻⁵. C'est significatif, et dans le
mauvais sens. Les deux politiques gagnent 100 % des parties, donc rien n'est perdu — mais
le banc ne doit pas publier que les bonnes lignes.

Ce n'est pas une spéculation sur la cause : rejouées à `VARIETY_BAND = 1.0` (argmax pur au
lieu du tirage parmi les attributs à EIG ≥ 0,9 × max), les mêmes parties passent à
**8,80 tours**. La bande de variété coûte donc **+0,15 tour** [+0,03 ; +0,27], p = 0,014 —
soit environ **les deux tiers** de l'écart. Le reste (≈ 0,09 tour) ne lui est pas
imputable et n'a pas été testé séparément.

C'est le prix assumé de la variété : sans la bande, la première question serait identique à
chaque partie. À Normal, la même bande ne coûte plus rien de mesurable (+0,09 tour,
p = 0,17). **Le compromis se paie là où le pool est petit.**

## Pourquoi l'écart grandit avec le pool

L'ancienne heuristique scorait **les 200 premiers attributs** de la liste triée. Le pool
réel en compte 347 à Easy, 504 à Normal, 605 à Hard, 688 à Impossible — elle en voyait donc
**58 %, 40 %, 33 % puis 29 %**. L'EIG score le pool entier, à coût O(1) par attribut après
agrégation. L'écart de tours suit exactement cette pente : −0,24 → +0,68 → +2,32 → +3,79.

Une part du gain mesuré ici est donc la **levée d'une troncature**, pas la supériorité
intrinsèque du critère d'information sur le critère d'équilibre. Le banc ne sépare pas les
deux contributions.

## Ce que cette mesure ne dit pas

1. **Aucun chiffre ne vient de parties réelles.** Il n'y en a pas : 26 `GameplaySession` en
   base de dev, dont **2** en akinetix, toutes deux de juin 2026 — donc antérieures au
   changement, portant la trace de l'ancienne heuristique (questions `genre:` uniquement plus
   trois attributs fins, 23 et 25 tours, deux défaites). Rien n'a été calibré là-dessus.
2. **Le bruit de couverture du catalogue n'est reproduit par aucun régime.** Le joueur répond
   sur l'œuvre qu'il a en tête, pas sur sa fiche AniList : quand il répond OUI à un tag
   qu'AniList n'a pas saisi, le moteur **pénalise la bonne cible**. Ce bruit est
   **asymétrique** — faux négatifs de catalogue ≫ faux positifs — alors que les deux régimes
   testés sont symétriques ou nuls. Le mesurer demanderait des parties réelles.
3. **Les taux d'ignorance sont une grille, pas une mesure.** `dk ∈ {0 ; 0,1 ; 0,2 ; 0,3}` est
   déclaré d'avance faute de données ; l'ignorance réelle dépend de l'espace de noms (un
   joueur connaît le genre, rarement le studio), ce que la grille traite uniformément.
4. **La cible est toujours dans le pool.** Elle est tirée parmi les œuvres que le moteur
   retient. Un joueur qui pense à une œuvre hors tranche perd à coup sûr, avec les deux
   politiques ; ce cas n'entre pas dans les chiffres.
5. **Un seul type de média** (Anime) et **une seule graine** (42) par cellule.

## Trouvailles annexes

- **L'espace `theme:` est vide.** 0 œuvre sur 2000 porte une clé `metadata` sur le chemin
  SQL (0 sur 2181 côté JSON) : la branche thème de `_item_attribute_set` est du code mort
  pour ce catalogue.
- **L'espace `fine:` est quasi vide** : 11 attributs distincts en tout, et 690 œuvres
  couvertes sur 2181. À Normal, 146 œuvres sur 500. Le pool réel est porté par les **tags**
  et les **studios**.
- **La première question d'une partie ignore les attributs fins.** `_start_classical_game`
  appelle `_propose_classical_question` **sans** passer `fine_attributes`, alors que tous les
  tours suivants les passent — l'ouverture est donc choisie sur un pool amputé de l'espace
  `fine:`. Comportement antérieur au changement, non corrigé ici, à consigner.

## Reproduire

```bash
python scripts/benchmark/akinetix_eig/bench.py --sweep \
    --difficulties Easy Normal Hard Impossible --regimes truthful noisy \
    --dont-know-grid 0 --games 300 --seed 42 --json diff.json

python scripts/benchmark/akinetix_eig/bench.py --sweep \
    --difficulties Normal --regimes truthful noisy \
    --dont-know-grid 0 0.1 0.2 0.3 --games 300 --seed 42 --json dk.json
```

Le banc est stochastique et reste hors CI ; ses fonctions pures sont testées dans
`tests/benchmark/test_akinetix_eig_bench.py` (23 tests), dont une preuve que la mémoïsation
utilisée pour tenir la grille ne déplace **aucun** tour.
