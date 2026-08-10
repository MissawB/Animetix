# Akinetix — Mesurer la sélection EIG sur le substrat de production

> Suite de [`2026-08-06-akinetix-eig-selection-design.md`](2026-08-06-akinetix-eig-selection-design.md).
> La politique livrée ne change pas : ce chantier la **mesure**.

## Pourquoi

La sélection par gain d'information attendu (EIG) est en service depuis le 2026-08-06.
Les seuls chiffres qui l'accompagnent vivent dans un message de commit (`6d125775`) :

```text
legacy :  18.5 tours,  67.5 % de reussite  (n=200, items=500)
   eig :  18.1 tours,  69.0 % de reussite  (n=200, items=500)
```

Deux problèmes, indépendants l'un de l'autre.

**1. L'écart n'est pas établi.** L'erreur type d'une proportion voisine de 0,68 sur
n = 200 vaut environ 3,3 points. L'écart observé en fait 1,5. Aucun test n'a été conduit ;
rien dans le dépôt ne dit que ce gain pourrait être du bruit.

**2. Le substrat n'est pas celui de production.** Le banc tirait genres, tags et studios
**indépendamment et uniformément** sur un catalogue synthétique. Le vrai catalogue est
massivement corrélé : « Shounen », « Action » et « Super Power » voyagent ensemble. C'est
précisément là qu'une politique gloutonne myope peut se tromper — la deuxième question
peut être quasi redondante avec la première alors que son EIG marginal la disait
excellente. Le banc synthétique était **structurellement aveugle** à ce mode d'échec.

## Ce qui n'existe pas, et ne sera donc pas utilisé

Aucun oracle ne sera calibré sur des parties réelles : **il n'y en a pas**. La base de
développement compte 26 `GameplaySession`, dont **2** en akinetix, toutes deux de juin 2026 —
donc antérieures au changement, et portant la trace de l'ancienne heuristique (uniquement
des questions `genre:` plus trois attributs fins, 23 et 25 tours, deux défaites). Calibrer
quoi que ce soit là-dessus serait de l'habillage.

## Substrat

**Le chemin de production est SQL.** `CatalogService.get_catalog` appelle
`sql_repository.get_catalog_by_type(media_type, limit=2000)` et ne retombe sur le JSON
`data/processed/` que si la requête ne rend rien. Le banc prend donc le chemin SQL en
premier, avec le JSON en repli explicite et **journalisé** — un banc qui ne dit pas sur
quel substrat il a tourné ne mesure rien.

Les deux substrats ne sont pas interchangeables, ce qui justifie à lui seul ce choix :

| Champ | SQL (prod) | JSON (repli) |
|---|---|---|
| `micro_tags` | **0 / 2000** | présent |
| `tags` | 1984 / 2000 | présent |
| `studios` | 1956 / 2000 | ~60 % |
| `metadata` (→ `theme:`) | **0 / 2000** | **0 / 2181** |

En production, `_item_tags` ne reçoit donc que les `tags` AniList.

**Tranches.** Celles que le joueur choisit vraiment, via `AKINETIX_DIFFICULTY_RANK` :
Easy 150, Normal 500, Hard 1200, Impossible 2000. Le catalogue est trié par popularité
décroissante (vérifié sur les deux substrats), donc la tranche est reproductible.

## Oracles

Trois régimes. Les deux premiers n'introduisent **aucun paramètre inventé**.

1. **`noisy`** — l'oracle actuel : OUI avec probabilité `P_TRUE_POSITIVE` si la cible porte
   l'attribut, `P_FALSE_POSITIVE` sinon. C'est exactement le modèle de vraisemblance que le
   moteur suppose : le moteur corrige sa propre copie. Conservé pour rester comparable au
   chiffre de `6d125775`, et à lire comme une **borne haute**, pas comme un chiffre de prod.

2. **`truthful`** — OUI si et seulement si le catalogue dit que la cible porte l'attribut.
   Zéro paramètre. Et **mal spécifié** vis-à-vis du moteur, qui suppose 10 % d'erreur : c'est
   le régime qui ressemble le plus à un joueur qui connaît l'œuvre qu'il a en tête.

3. **Balayage `dont_know_rate` ∈ {0 ; 0,1 ; 0,2 ; 0,3}** — un joueur ignore le studio et les
   tags obscurs, et répond « JE NE SAIS PAS » (vraisemblance 0,5/0,5, donc posterior
   inchangé). Plutôt que de choisir un taux — que j'inventerais —, on balaye une grille
   déclarée et on rapporte le déplacement de l'écart EIG − legacy le long de cette grille.
   Un balayage avoue son ignorance ; un chiffre unique la cache.

**Ce que même le régime `truthful` ne reproduit pas, et que le rapport doit dire :** le
joueur répond sur l'œuvre qu'il a en tête, pas sur sa fiche AniList. Quand il répond OUI à
un tag qu'AniList n'a pas saisi, le moteur **pénalise la bonne cible**. Ce bruit de
couverture est asymétrique — faux négatifs de catalogue ≫ faux positifs — et aucun des
trois régimes ne le porte. Le mesurer demanderait des parties réelles.

## Comparaison

**Appariement par construction.** Une seule boucle : pour chaque partie on tire une cible
et une graine d'oracle **une fois**, puis on les joue avec les deux politiques. Le banc
actuel lançait deux passes séparées et comptait sur une consommation identique du RNG pour
que les cibles coïncident — vrai par accident, pas par construction.

**Tests appariés**, parce que c'est le seul moyen de trancher 1,5 point :

- réussite → **McNemar exact** (binomial sur les paires discordantes ; pas d'approximation
  χ², les discordances seront peu nombreuses) ;
- tours → **Wilcoxon signé** ;
- plus un intervalle de confiance à 95 % sur la différence appariée de moyenne des tours.

## Architecture

`scripts/benchmark/akinetix_eig/`, sur le modèle de `scripts/benchmark/prompt_guard/`
(seul banc du dépôt dont les chiffres sont publiés, et seul dont les fonctions pures sont
sous test) :

| Module | Rôle |
|---|---|
| `catalog.py` | charge le substrat (SQL, repli JSON **bruyant**), tranche par difficulté |
| `oracle.py` | les trois régimes de réponse, purs et déterministes à RNG donné |
| `policies.py` | les deux bras substitués : `legacy` (tronqué à 200) et `full` (même critère, tout le pool) |
| `paired.py` | McNemar exact, Wilcoxon signé, IC de la différence appariée |
| `bench.py` | boucle appariée à N bras + CLI + sortie JSON |

### Le troisième bras, ajouté après la première mesure

La première version de ce banc ne comparait que `legacy` et `eig`, et concluait à un gain
du critère d'information. **C'était une confusion** : l'ancienne heuristique cumulait un
critère (équilibre du partage) **et** une troncature aux 200 premiers attributs, alors que
le pool réel en compte jusqu'à 688. Le bras `full` — le **même critère**, sans la troncature
— sépare les deux contributions. Résultat : `full` et `eig` ne se distinguent nulle part.

Le catalogue **Game** fournit en prime un témoin naturel : ses **37 attributs** passent sous
le plafond de 200, donc la troncature n'y opère pas et les trois bras y sont le même
algorithme. Ils y rendent le même chiffre — ce qui vaut confirmation indépendante.

`backend/scripts/benchmark_akinetix_eig.py` est **remplacé** : il n'était pas testable, pas
testé, et son substrat est celui qu'on corrige.

Modules ASCII, comme le reste de `scripts/benchmark/`.

## Tests

Le banc lui-même est stochastique et reste hors CI. Ses **fonctions pures** entrent sous
test dans `tests/benchmark/test_akinetix_eig_bench.py` :

- oracle `truthful` : rend OUI ssi le catalogue le dit, sans aléa ;
- oracle `noisy` : à RNG contrôlé, respecte `p_tp` / `p_fp` ;
- `dont_know_rate` : produit « JE NE SAIS PAS » au taux déclaré, et cette réponse laisse le
  posterior inchangé ;
- McNemar exact : p = 1 sur des paires symétriques, p petit sur un déséquilibre franc,
  et la valeur exacte sur un cas calculé à la main ;
- Wilcoxon : signe correct sur des données construites ;
- IC apparié : contient 0 quand les deux politiques sont identiques ;
- chargement : la tranche de difficulté rend exactement N éléments, dans l'ordre.

## Périmètre

Aucune modification du moteur, de `eig.py`, de l'API, des sérialiseurs ou du frontend.
La politique en service ne bouge pas. Ce chantier produit un banc, un rapport, et un
chiffre honnête dans `TODO.md` — gain confirmé ou gain non établi, selon ce qui sort.
