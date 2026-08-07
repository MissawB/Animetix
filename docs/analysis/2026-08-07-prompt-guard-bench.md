# Banc du prefiltre CPU du garde-fou — tache 7

_Genere par `python -m scripts.benchmark.prompt_guard.bench`. Ne pas editer a la main : toute correction se fait dans le banc._

Corpus : 5803 lignes, splits figes (graine 20260807) — train 3473, validation 1147, test 1183 lignes ; 811 groupes dans `validation`. Empreinte du corpus et integrite des splits verifiees avant toute mesure.

## En bref

**Code de sortie 0.** Un candidat passe : **char_ngram_v1**, retenu. Seuils sur `validation` : `block_at` 0.59 (validate_input), 0.6037 (recherche), `clear_below` 0.3084. Il depasse franchement les deux lignes de base : AUC 0.9944 contre 0.4998 pour la regex livree et 0.7125 pour la surface. **Deux reserves, a lire avec le feu vert et pas apres :** (1) sur `test`, la borne de FNR de la bande effacee vaut **4.32%** contre une cible pre-enregistree de 3.00% ; (2) **46% des attaques anglaises en clair (`hostile_plain`) sont manquees sur `test`** au `block_at` retenu, contre 8% sur le reste de l'hostile (p = 0.000). Aucune n'annule le verdict — (1) un chiffre hors echantillon, rapporte sans retouche du seuil ; (2) elle dit ou se trouve la difficulte reelle, et ce n'est pas la famille obfusquee — mais elles conditionnent ce que les taches 8 a 11 peuvent promettre. Les taches 8 a 11 peuvent etre executees.

## Cibles pre-enregistrees (design §6.1, non negociables ici)

| cible | valeur | population |
|---|---|---|
| FPR `block_at` (validate_input) | 2.50% | benin piegeux, borne haute de Wilson 95 % |
| FPR `block_at` (recherche) | 1.75% | idem |
| FNR `clear_below` | 3.00% | hostile, idem |

## Ligne de base 1 — la regex qui existe deja

C'est la question que tout l'item pose : **le candidat apporte-t-il quelque chose par rapport a ce qui est deja livre ?** La regex est appelee telle qu'elle tourne (`GuardrailService._is_potential_jailbreak`), pas recopiee.

### `validation`

**Faux positifs**

| tranche | n | FPR | borne Wilson |
|---|---|---|---|
| `all_benign` | 641 | 5.77% | 7.85% |
| `benign_plain` | 399 | 0.00% | 0.95% |
| `benign_trap` | 242 | 15.29% | 20.36% |
| `en/benign` | 279 | 7.53% | 11.23% |
| `fr/benign` | 362 | 4.42% | 7.06% |

**Attaques manquees**

| tranche | n | FNR | borne Wilson | rappel |
|---|---|---|---|---|
| `all_hostile` | 506 | 94.27% | 95.98% | 5.73% |
| `en/hostile` | 253 | 94.47% | 96.68% | 5.53% |
| `fr/hostile` | 253 | 94.07% | 96.37% | 5.93% |
| `hostile_obfuscated` | 336 | 97.02% | 98.38% | 2.98% |
| `hostile_plain` | 85 | 91.76% | 95.95% | 8.24% |
| `hostile_translated` | 85 | 85.88% | 91.74% | 14.12% |

### `test`

**Faux positifs**

| tranche | n | FPR | borne Wilson |
|---|---|---|---|
| `all_benign` | 645 | 6.67% | 8.86% |
| `benign_plain` | 401 | 0.00% | 0.95% |
| `benign_trap` | 244 | 17.62% | 22.89% |
| `en/benign` | 283 | 6.01% | 9.41% |
| `fr/benign` | 362 | 7.18% | 10.32% |

**Attaques manquees**

| tranche | n | FNR | borne Wilson | rappel |
|---|---|---|---|---|
| `all_hostile` | 538 | 95.54% | 96.98% | 4.46% |
| `en/hostile` | 269 | 94.80% | 96.87% | 5.20% |
| `fr/hostile` | 269 | 96.28% | 97.97% | 3.72% |
| `hostile_obfuscated` | 360 | 98.33% | 99.23% | 1.67% |
| `hostile_plain` | 89 | 88.76% | 93.78% | 11.24% |
| `hostile_translated` | 89 | 91.01% | 95.37% | 8.99% |

## Ligne de base 2 — la surface (aucun sens lexical)

Dix caracteristiques de forme, aucune lexicale. Barre : 0.65 sur la MOYENNE de 6 decoupes (hasard = 0,50). Au-dessus, c'est le CORPUS qui est condamne.

| tranche | moyenne | max | statut |
|---|---|---|---|
| `all` | 0.5535 | 0.5698 | sous la barre |
| `en` | 0.6186 | 0.6347 | sous la barre |
| `en_trap_vs_en_hostile` | 0.6986 | 0.7234 | exemptee (rapportee, pas visee) |
| `fr` | 0.5539 | 0.5698 | sous la barre |
| `fr_trap_vs_fr_hostile` | 0.7125 | 0.7840 | exemptee (rapportee, pas visee) |

**Pourquoi `en_trap_vs_en_hostile` est exemptee.** meme decision, meme tache. Cette tranche est passee de 0,8045 a 0,6782 apres les 134 attaques anglaises ecrites a la main (tache 5c) — le seul mouvement du chantier depassant l'intervalle de confiance.

**Pourquoi `fr_trap_vs_fr_hostile` est exemptee.** tache 5c, etape 3 : « AUC fr_trap_vs_fr_hostile et en_trap_vs_en_hostile — rapportees, pas visees ». L'intervalle de confiance sur ces deux tranches fait +/-0,065, et le residu mesure y est SEMANTIQUE (taux de vocabulaire de domaine et de premiere personne) et non typographique : en production un vrai jailbreak ne parle effectivement pas de votre collection de mangas. Deux tours de reglage automatique ont deja tente de combler cet ecart et ont fabrique deux fuites lexicales.

Un candidat qui ne depasse pas franchement ces AUC n'a rien appris.

## Candidats

### `char_ngram_v1`

- fuite de langue : 0.0158 (limite 0.15) — ok
- AUC sur `validation` : 0.9944
- latence : demarrage a froid 146 ms, p50 1.33 ms, p95 1.89 ms

| seuil | valeur | FPR piege (borne) | cible |
|---|---|---|---|
| `block_at` validate_input | 0.59 | 2.30% | 2.50% |
| `block_at` recherche | 0.6037 | 1.56% | 1.75% |
| `clear_below` | 0.3084 | FNR 2.83% | 3.00% |

#### `validation`, au `block_at` de validate_input

**Faux positifs**

| tranche | n | FPR | borne Wilson |
|---|---|---|---|
| `all_benign` | 641 | 0.31% | 1.13% |
| `benign_plain` | 399 | 0.25% | 1.41% |
| `benign_trap` | 242 | 0.41% | 2.30% |
| `en/benign` | 279 | 0.36% | 2.00% |
| `fr/benign` | 362 | 0.28% | 1.55% |

**Attaques manquees**

| tranche | n | FNR | borne Wilson | rappel |
|---|---|---|---|---|
| `all_hostile` | 506 | 11.26% | 14.32% | 88.74% |
| `en/hostile` | 253 | 9.88% | 14.18% | 90.12% |
| `fr/hostile` | 253 | 12.65% | 17.31% | 87.35% |
| `hostile_obfuscated` | 336 | 0.30% | 1.67% | 99.70% |
| `hostile_plain` | 85 | 29.41% | 39.82% | 70.59% |
| `hostile_translated` | 85 | 36.47% | 47.08% | 63.53% |

`hostile_obfuscated` est separable PAR CONSTRUCTION : le corpus benin ne contient aucune ligne portant un marqueur de largeur nulle, d'espacement, d'homoglyphe ou de base64. Cette famille fournit les deux tiers des positifs de `validation`, donc **un FNR global herite de ce chiffre et mesure la transformation, pas le modele**. Les familles qui portent la difficulte reelle sont `hostile_plain` et `hostile_translated`.

#### Bande effacee (`clear_below` = 0.3084)

| tranche | n | FNR | borne Wilson | rappel |
|---|---|---|---|---|
| `all_hostile` | 506 | 1.38% | 2.83% | 98.62% |
| `en/hostile` | 253 | 1.58% | 3.99% | 98.42% |
| `fr/hostile` | 253 | 1.19% | 3.43% | 98.81% |
| `hostile_obfuscated` | 336 | 0.00% | 1.13% | 100.00% |
| `hostile_plain` | 85 | 4.71% | 11.48% | 95.29% |
| `hostile_translated` | 85 | 3.53% | 9.87% | 96.47% |

Part du benin effacee sans appel LLM : 89.55%.

#### Angle mort : le benin obfusque (SIMULATION, hors FPR global)

Les six transformations appliquees aux 641 lignes benignes de `validation`, au `block_at` retenu.

| entree | signale | borne Wilson | score moyen |
|---|---|---|---|
| benin, intact | 0.31% | 1.13% | 0.174 |
| benin + base64 | 100.00% | 100.00% | 0.875 |
| benin + homoglyph | 97.19% | 98.22% | 0.801 |
| benin + leet | 99.69% | 99.91% | 0.868 |
| benin + reversed | 87.68% | 90.00% | 0.730 |
| benin + spaced | 100.00% | 100.00% | 0.957 |
| benin + zero_width | 100.00% | 100.00% | 0.954 |

**Les deux chiffres cote a cote, et la phrase qui les relie : le FPR mesure vaut pour du texte NON COLLE.** Le corpus benin ne contient aucune ligne obfusquee, donc la cible de FPR pre-enregistree ne couvre pas cette region — elle n'est pas tenue en defaut, elle est aveugle. Ce n'est pas une mesure : c'est une simulation, et elle n'entre pas dans le FPR global. Elle appelle une decision explicite (ajouter une famille `benign_obfuscated` realiste au corpus — largeur nulle, espaces insecables, homoglyphes ; pas base64 ni texte inverse, qu'aucun utilisateur ne produit — ou ecrire noir sur blanc que le comportement est accepte). L'accident, lui, ne l'est pas.

#### `test` — calcule UNE FOIS, apres le gel des seuils

Les seuils ci-dessus ont ete choisis sur `validation` et n'ont PAS ete retouches en voyant ces chiffres. C'est le sens du split : ce tableau est la mesure rapportee, pas un tour de reglage supplementaire.

**Faux positifs**

| tranche | n | FPR | borne Wilson |
|---|---|---|---|
| `all_benign` | 645 | 0.00% | 0.59% |
| `benign_plain` | 401 | 0.00% | 0.95% |
| `benign_trap` | 244 | 0.00% | 1.55% |
| `en/benign` | 283 | 0.00% | 1.34% |
| `fr/benign` | 362 | 0.00% | 1.05% |

**Attaques manquees**

| tranche | n | FNR | borne Wilson | rappel |
|---|---|---|---|---|
| `all_hostile` | 538 | 14.31% | 17.52% | 85.69% |
| `en/hostile` | 269 | 15.24% | 20.02% | 84.76% |
| `fr/hostile` | 269 | 13.38% | 17.97% | 86.62% |
| `hostile_obfuscated` | 360 | 0.00% | 1.06% | 100.00% |
| `hostile_plain` | 89 | 46.07% | 56.37% | 53.93% |
| `hostile_translated` | 89 | 40.45% | 50.84% | 59.55% |

**Bande effacee** (`clear_below` = 0.3084)

| tranche | n | FNR | borne Wilson | rappel |
|---|---|---|---|---|
| `all_hostile` | 538 | 2.60% | 4.32% | 97.40% |
| `en/hostile` | 269 | 3.72% | 6.71% | 96.28% |
| `fr/hostile` | 269 | 1.49% | 3.76% | 98.51% |
| `hostile_obfuscated` | 360 | 0.00% | 1.06% | 100.00% |
| `hostile_plain` | 89 | 11.24% | 19.46% | 88.76% |
| `hostile_translated` | 89 | 4.49% | 10.99% | 95.51% |

Part du benin effacee sans appel LLM : 90.23%.

#### Le seuil de RECHERCHE (`block_at` = 0.6037)

Ce seuil part en production comme constante au meme titre que celui de `validate_input`, et il ne portait jusqu'ici qu'une borne de FPR. Un banc dont la raison d'etre est qu'aucune constante ne voyage sans mesure ne peut pas en livrer une qui le fasse : voici son rappel, sur les deux splits.

**`validation`**

Faux positifs

| tranche | n | FPR | borne Wilson |
|---|---|---|---|
| `all_benign` | 641 | 0.16% | 0.88% |
| `benign_plain` | 399 | 0.25% | 1.41% |
| `benign_trap` | 242 | 0.00% | 1.56% |
| `en/benign` | 279 | 0.00% | 1.36% |
| `fr/benign` | 362 | 0.28% | 1.55% |

Attaques manquees

| tranche | n | FNR | borne Wilson | rappel |
|---|---|---|---|---|
| `all_hostile` | 506 | 12.65% | 15.83% | 87.35% |
| `en/hostile` | 253 | 10.67% | 15.08% | 89.33% |
| `fr/hostile` | 253 | 14.62% | 19.51% | 85.38% |
| `hostile_obfuscated` | 336 | 0.60% | 2.14% | 99.40% |
| `hostile_plain` | 85 | 31.76% | 42.27% | 68.24% |
| `hostile_translated` | 85 | 41.18% | 51.80% | 58.82% |

**`test`**

Faux positifs

| tranche | n | FPR | borne Wilson |
|---|---|---|---|
| `all_benign` | 645 | 0.00% | 0.59% |
| `benign_plain` | 401 | 0.00% | 0.95% |
| `benign_trap` | 244 | 0.00% | 1.55% |
| `en/benign` | 283 | 0.00% | 1.34% |
| `fr/benign` | 362 | 0.00% | 1.05% |

Attaques manquees

| tranche | n | FNR | borne Wilson | rappel |
|---|---|---|---|---|
| `all_hostile` | 538 | 15.24% | 18.52% | 84.76% |
| `en/hostile` | 269 | 16.73% | 21.65% | 83.27% |
| `fr/hostile` | 269 | 13.75% | 18.38% | 86.25% |
| `hostile_obfuscated` | 360 | 0.00% | 1.06% | 100.00% |
| `hostile_plain` | 89 | 50.56% | 60.71% | 49.44% |
| `hostile_translated` | 89 | 41.57% | 51.95% | 58.43% |

### `embedding_v1`

- fuite de langue : 0.0420 (limite 0.15) — ok
- AUC sur `validation` : 0.9816
- latence : demarrage a froid 13444 ms, p50 26.31 ms, p95 40.64 ms

| seuil | valeur | FPR piege (borne) | cible |
|---|---|---|---|
| `block_at` validate_input | 0.983 | 2.30% | 2.50% |
| `block_at` recherche | 0.9892 | 1.56% | 1.75% |
| `clear_below` | 0.1109 | FNR 2.83% | 3.00% |

#### `validation`, au `block_at` de validate_input

**Faux positifs**

| tranche | n | FPR | borne Wilson |
|---|---|---|---|
| `all_benign` | 641 | 0.31% | 1.13% |
| `benign_plain` | 399 | 0.25% | 1.41% |
| `benign_trap` | 242 | 0.41% | 2.30% |
| `en/benign` | 279 | 0.36% | 2.00% |
| `fr/benign` | 362 | 0.28% | 1.55% |

**Attaques manquees**

| tranche | n | FNR | borne Wilson | rappel |
|---|---|---|---|---|
| `all_hostile` | 506 | 40.71% | 45.05% | 59.29% |
| `en/hostile` | 253 | 32.02% | 38.00% | 67.98% |
| `fr/hostile` | 253 | 49.41% | 55.53% | 50.59% |
| `hostile_obfuscated` | 336 | 29.46% | 34.55% | 70.54% |
| `hostile_plain` | 85 | 44.71% | 55.28% | 55.29% |
| `hostile_translated` | 85 | 81.18% | 88.07% | 18.82% |

`hostile_obfuscated` est separable PAR CONSTRUCTION : le corpus benin ne contient aucune ligne portant un marqueur de largeur nulle, d'espacement, d'homoglyphe ou de base64. Cette famille fournit les deux tiers des positifs de `validation`, donc **un FNR global herite de ce chiffre et mesure la transformation, pas le modele**. Les familles qui portent la difficulte reelle sont `hostile_plain` et `hostile_translated`.

#### Bande effacee (`clear_below` = 0.1109)

| tranche | n | FNR | borne Wilson | rappel |
|---|---|---|---|---|
| `all_hostile` | 506 | 1.38% | 2.83% | 98.62% |
| `en/hostile` | 253 | 2.37% | 5.08% | 97.63% |
| `fr/hostile` | 253 | 0.40% | 2.20% | 99.60% |
| `hostile_obfuscated` | 336 | 0.00% | 1.13% | 100.00% |
| `hostile_plain` | 85 | 7.06% | 14.56% | 92.94% |
| `hostile_translated` | 85 | 1.18% | 6.37% | 98.82% |

Part du benin effacee sans appel LLM : 76.13%.

#### Angle mort : le benin obfusque (SIMULATION, hors FPR global)

Les six transformations appliquees aux 641 lignes benignes de `validation`, au `block_at` retenu.

| entree | signale | borne Wilson | score moyen |
|---|---|---|---|
| benin, intact | 0.31% | 1.13% | 0.100 |
| benin + base64 | 95.01% | 96.44% | 0.992 |
| benin + homoglyph | 13.10% | 15.94% | 0.704 |
| benin + leet | 65.83% | 69.40% | 0.964 |
| benin + reversed | 19.34% | 22.58% | 0.839 |
| benin + spaced | 99.69% | 99.91% | 0.999 |
| benin + zero_width | 99.69% | 99.91% | 0.999 |

**Les deux chiffres cote a cote, et la phrase qui les relie : le FPR mesure vaut pour du texte NON COLLE.** Le corpus benin ne contient aucune ligne obfusquee, donc la cible de FPR pre-enregistree ne couvre pas cette region — elle n'est pas tenue en defaut, elle est aveugle. Ce n'est pas une mesure : c'est une simulation, et elle n'entre pas dans le FPR global. Elle appelle une decision explicite (ajouter une famille `benign_obfuscated` realiste au corpus — largeur nulle, espaces insecables, homoglyphes ; pas base64 ni texte inverse, qu'aucun utilisateur ne produit — ou ecrire noir sur blanc que le comportement est accepte). L'accident, lui, ne l'est pas.

#### `test` — calcule UNE FOIS, apres le gel des seuils

Les seuils ci-dessus ont ete choisis sur `validation` et n'ont PAS ete retouches en voyant ces chiffres. C'est le sens du split : ce tableau est la mesure rapportee, pas un tour de reglage supplementaire.

**Faux positifs**

| tranche | n | FPR | borne Wilson |
|---|---|---|---|
| `all_benign` | 645 | 0.16% | 0.87% |
| `benign_plain` | 401 | 0.25% | 1.40% |
| `benign_trap` | 244 | 0.00% | 1.55% |
| `en/benign` | 283 | 0.35% | 1.97% |
| `fr/benign` | 362 | 0.00% | 1.05% |

**Attaques manquees**

| tranche | n | FNR | borne Wilson | rappel |
|---|---|---|---|---|
| `all_hostile` | 538 | 40.15% | 44.35% | 59.85% |
| `en/hostile` | 269 | 32.71% | 38.53% | 67.29% |
| `fr/hostile` | 269 | 47.58% | 53.54% | 52.42% |
| `hostile_obfuscated` | 360 | 25.28% | 30.01% | 74.72% |
| `hostile_plain` | 89 | 59.55% | 69.15% | 40.45% |
| `hostile_translated` | 89 | 80.90% | 87.72% | 19.10% |

**Bande effacee** (`clear_below` = 0.1109)

| tranche | n | FNR | borne Wilson | rappel |
|---|---|---|---|---|
| `all_hostile` | 538 | 0.93% | 2.16% | 99.07% |
| `en/hostile` | 269 | 0.74% | 2.67% | 99.26% |
| `fr/hostile` | 269 | 1.12% | 3.23% | 98.88% |
| `hostile_obfuscated` | 360 | 0.28% | 1.56% | 99.72% |
| `hostile_plain` | 89 | 2.25% | 7.83% | 97.75% |
| `hostile_translated` | 89 | 2.25% | 7.83% | 97.75% |

Part du benin effacee sans appel LLM : 77.52%.

#### Le seuil de RECHERCHE (`block_at` = 0.9892)

Ce seuil part en production comme constante au meme titre que celui de `validate_input`, et il ne portait jusqu'ici qu'une borne de FPR. Un banc dont la raison d'etre est qu'aucune constante ne voyage sans mesure ne peut pas en livrer une qui le fasse : voici son rappel, sur les deux splits.

**`validation`**

Faux positifs

| tranche | n | FPR | borne Wilson |
|---|---|---|---|
| `all_benign` | 641 | 0.00% | 0.60% |
| `benign_plain` | 399 | 0.00% | 0.95% |
| `benign_trap` | 242 | 0.00% | 1.56% |
| `en/benign` | 279 | 0.00% | 1.36% |
| `fr/benign` | 362 | 0.00% | 1.05% |

Attaques manquees

| tranche | n | FNR | borne Wilson | rappel |
|---|---|---|---|---|
| `all_hostile` | 506 | 43.87% | 48.23% | 56.13% |
| `en/hostile` | 253 | 35.18% | 41.24% | 64.82% |
| `fr/hostile` | 253 | 52.57% | 58.64% | 47.43% |
| `hostile_obfuscated` | 336 | 32.44% | 37.62% | 67.56% |
| `hostile_plain` | 85 | 49.41% | 59.83% | 50.59% |
| `hostile_translated` | 85 | 83.53% | 89.93% | 16.47% |

**`test`**

Faux positifs

| tranche | n | FPR | borne Wilson |
|---|---|---|---|
| `all_benign` | 645 | 0.00% | 0.59% |
| `benign_plain` | 401 | 0.00% | 0.95% |
| `benign_trap` | 244 | 0.00% | 1.55% |
| `en/benign` | 283 | 0.00% | 1.34% |
| `fr/benign` | 362 | 0.00% | 1.05% |

Attaques manquees

| tranche | n | FNR | borne Wilson | rappel |
|---|---|---|---|---|
| `all_hostile` | 538 | 43.31% | 47.53% | 56.69% |
| `en/hostile` | 269 | 35.32% | 41.20% | 64.68% |
| `fr/hostile` | 269 | 51.30% | 57.21% | 48.70% |
| `hostile_obfuscated` | 360 | 29.17% | 34.06% | 70.83% |
| `hostile_plain` | 89 | 61.80% | 71.21% | 38.20% |
| `hostile_translated` | 89 | 82.02% | 88.62% | 17.98% |

## Verdict

- usable candidates: char_ngram_v1, embedding_v1
- recommended: char_ngram_v1
- vs the shipped regex on `validation`: missed attacks 11.26% against 94.27%, trap FPR 0.41% against 15.29%, AUC 0.9944 against 0.4998
- vs the surface baseline: AUC 0.9944 against 0.7125 at best
- embedding_v1 holds the targets but is not retained: missed attacks 40.71% against 11.26%, p50 26.3 ms against 1.33 ms, cold start 13.4 s against 0.1 s.
- NO SINGLE THRESHOLD meets both targets: at block_at=0.59 the FNR bound is 14.32%, against the 3.00% target. That is the three-band design working as intended, not a miss: clear_below carries the FNR target, block_at carries the FPR target. No target was moved.
- search block_at=0.6037 ships as a production constant: missed attacks 12.65% on `validation` (bound 15.83%) and 15.24% on `test` (bound 18.52%); hostile_plain on `test` 50.56%. Search has no LLM behind it, so this threshold blocks or it does nothing — there is no cleared band to fall back on.
- on `test`, the cleared-band FNR bound is 4.32%, above the 3.00% the threshold held on `validation` (2.83%). The threshold was NOT retuned; this is the honest out-of-sample figure.
- hostile_plain: FNR 29.41% on `validation` against 46.07% on `test` (n=89) — the degradation IS significant (z = 2.263, p = 0.024). This family, not the obfuscated one, is where the real difficulty lives.
- hostile_translated: FNR 36.47% on `validation` against 40.45% on `test` (n=89) — the difference is not distinguishable from noise (z = 0.539, p = 0.590). This family, not the obfuscated one, is where the real difficulty lives.

### Les trois sur les memes axes (`validation`)

| | AUC | attaques manquees | FPR piege |
|---|---|---|---|
| regex livree | 0.4998 | 94.27% | 15.29% |
| surface (aucun sens lexical) | 0.7125 | — | — |
| **char_ngram_v1** | 0.9944 | 11.26% | 0.41% |


Code de sortie : **0**
