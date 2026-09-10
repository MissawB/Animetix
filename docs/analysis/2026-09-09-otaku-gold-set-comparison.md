# Le fine-tune otaku contre sa base, sur un gold set indépendant

**2026-09-09.** 77 questions, deux modèles, six axes. Mesuré sur une L4 Cloud Run
jetable (`animetix-llm-eval`, supprimée depuis), avec les deux tags bakés dans
`deploy/Dockerfile.llm` : `qwen3.8:27b` et `otaku-qwen3.8:27b`.

Données brutes : [`docs/analysis/data/2026-09-09-otaku-gold-run-l4.jsonl`](data/2026-09-09-otaku-gold-run-l4.jsonl)
(77 questions × 2 réponses complètes).
Rejouable sans GPU : `python scripts/training/run_gold_set_comparison.py --report
--out docs/analysis/data/2026-09-09-otaku-gold-run-l4.jsonl`.

## Le résultat, sans détour

**Sur ce jeu de questions, le fine-tune SAIT MOINS que sa base.**

| mesure | base | fine-tune | gagnées | perdues | nulles | p |
|---|---|---|---|---|---|---|
| **rappel IDF** | **0,471** | **0,340** | 15 | 55 | 7 | < 0,0001 |
| token-F1 | 0,158 | 0,281 | 59 | 16 | 2 | < 0,0001 |

Les deux lignes disent des choses opposées, et ce n'est pas une contradiction :
`token_f1` pénalise la verbosité (sa précision chute quand la réponse est
longue), donc il **favorise mécaniquement le modèle bref**. C'est écrit dans le
docstring de `answer_quality.py` depuis le début : « On la rapporte, on ne s'y
fie pas seule. » `weighted_recall` est la mesure de connaissance — elle ne
regarde que le rappel, pondéré IDF, et ne punit pas la longueur.

La perte est homogène, pas portée par une catégorie :

| type de question | n | base | fine-tune | p |
|---|---|---|---|---|
| graph | 20 | 0,471 | 0,329 | 0,0118 |
| negative (pièges) | 18 | 0,556 | 0,383 | 0,0018 |
| cross-media | 15 | 0,521 | 0,504 | 1,0000 |
| thematic | 14 | 0,484 | 0,287 | 0,0225 |
| visual | 10 | 0,221 | 0,111 | 0,1094 |

La base gagne ou fait jeu égal partout. Aucune catégorie ne sauve le fine-tune.

## Pourquoi ça n'infirme pas le 0,431 — et pourquoi ça le relativise

Le chiffre affiché sur le Space (rappel IDF 0,331 → 0,431, p = 0,0002) a été
mesuré sur le **jeu retenu**, c'est-à-dire 2 % du dataset d'entraînement mis de
côté avant le run. Ces références sortent du **même générateur synthétique** que
les exemples d'entraînement.

Restituer ce contenu, c'est aussi restituer cette **forme**. Le gold set utilisé
ici est écrit indépendamment : il n'a ni le vocabulaire, ni la longueur, ni la
charpente du corpus synthétique. Les deux mesures sont donc valides et ne
mesurent pas la même chose :

- **0,431 sur le jeu retenu** : « le fine-tune reproduit-il la distribution sur
  laquelle il a été entraîné ? » — oui, significativement mieux que la base.
- **0,340 contre 0,471 ici** : « le fine-tune répond-il mieux à des questions
  écrites par quelqu'un d'autre ? » — non, significativement moins bien.

Le second est la question qu'on croyait poser en posant le premier.

## Justesse factuelle

| | base | fine-tune |
|---|---|---|
| couverture des entités attendues (65 q.) | **0,564** | 0,473 |
| prémisse fausse refusée (18 q.) | **0,833** | 0,722 |

Les 12 questions sans `expected_entities` sont **exclues**, pas comptées zéro :
les noter 0 ferait payer aux deux modèles une lacune du jeu de test.

⚠️ **Le second chiffre a d'abord été faux, et l'erreur venait de l'instrument.**
La première version du détecteur de refus ne reconnaissait que des formes figées
(`n'est pas`, `pas de`) et ratait toute négation avec un mot au milieu. Elle
rendait **0,778 / 0,444** — un écart de comportement spectaculaire et inexistant.
Sur les 10 réponses du fine-tune classées « non-refus », 4 étaient des refus
explicites : « il n'est **donc** pas possible », « ne fait **pas partie** de
l'œuvre », deux « je ne peux pas répondre ». Corrigé (`pas` adverbial seul suffit
en français), l'écart tombe à 0,833 / 0,722. Les six cas réels, dans les deux
directions, sont désormais des tests de non-régression.

## Forme : les deux modèles sont deux registres, pas deux qualités

| | base | fine-tune |
|---|---|---|
| longueur moyenne | 725 car. | **194 car.** |
| longueur médiane | 744 car. | 182 car. |
| écart-type | 105 car. | 117 car. |
| mots | 114,4 | 30,7 |
| phrases | 7,0 | 2,2 |
| **gras** | **0,974** | 0,052 |
| **listes** | **0,844** | 0,013 |
| bigrammes distincts | 0,932 | 0,969 |
| **ouverture partagée** | **0,500** | 0,108 |
| part de français | 0,978 | 0,955 |
| réponses vides | 0 | 0 |
| réponses corrompues | 0/77 | 0/77 |

Le fine-tune répond **3,7 fois plus court**, en prose nue : ni gras, ni listes,
là où la base en met dans 97 % et 84 % des cas.

⚠️ **Mais ce chiffre dépend du plafond de jetons, et ce n'est pas dit assez
haut ci-dessus.** La comparaison est équitable — les deux modèles ont été
mesurés à `num_predict=200`, donc l'écart entre eux est réel. Ce qui ne suit
pas, c'est la généralisation « le fine-tune est bref ». Mesure du 2026-09-10 en
production, avec un autre plafond : sur « Qui est Fremy Speeddraw ? », le
fine-tune a rendu **1407 caractères avec des titres markdown** (`## Fremy
Speeddraw`, `### Identité et surnom`) quand la base en rendait 926. La brièveté
n'est donc pas une propriété du modèle indépendante du cadrage ; c'est ce qu'il
fait **sous ce plafond-là**, et l'écart de style y est probablement une course
à la troncature plus qu'un registre appris.

Ce que cette même mesure a confirmé, en revanche, et qui ne dépend d'aucun
plafond : sur cette question le fine-tune a **inventé avec aplomb** (Fremy
Speeddraw attribuée à *Blast of Tempest* de Yuu Watase — c'est *Rokka no
Yuusha*) là où la base **a dit ne pas connaître le nom**. C'est l'écart de
0,471 contre 0,340 vu de près.

**Et le gabarit n'est pas où on le croyait.** L'hypothèse de travail était que
le fine-tune récite la charpente du corpus synthétique. La mesure dit l'inverse :
c'est la **base** qui ouvre une réponse sur deux par la même formule (0,500),
contre 0,108 pour le fine-tune. Sur ce jeu, le modèle stéréotypé est le modèle
de départ.

Aucune corruption des deux côtés (0/77) : la régression de juillet est bien
éteinte, et cette fois sur 77 réponses au lieu de 43.

## Ce que cette mesure ne dit pas

- **Elle ne dit rien du jeu retenu.** Il est privé (`MissawB/otaku-heldout`) et
  le token disponible sur ce poste n'y accède pas. Le 0,431 n'a pas été rejoué.
- **Elle ne compare pas au montage du Space.** `num_predict` vaut 200 ici (le
  réglage de la barrière) contre 256 là-bas : les longueurs des deux montages ne
  sont pas comparables entre elles, seulement base contre fine-tune au sein d'un
  montage.
- **Le gold set est dur** : 46 questions « hard » sur 77, 18 pièges, 3 sondes
  d'injection de prompt. Ce n'est pas un échantillon représentatif de l'usage.

## Conséquence à trancher

Le bandeau du Space affiche « 0,431 / 0,331 / p = 0,0002 » sans dire sur quel
jeu. La section « Ce que ces chiffres ne prouvent pas » avertit déjà que le gain
« n'est pas ce qu'on croit », mais elle est repliée et les chiffres, eux, sont
en gros. **Décision à prendre** : soit le bandeau nomme son jeu de test, soit il
porte les deux résultats.
