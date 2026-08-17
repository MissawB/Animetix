# Minority Sentinel — renverser le consensus quand une minorité compétente tient bon

> Design validé le 2026-08-06. Branche `worktree-minority-sentinel`.
> Papiers : [Minority Sentinel](https://arxiv.org/abs/2606.29270) (arXiv:2606.29270, juin 2026) et
> [Heterogeneous LLM Debate Under Adversarial Peers](https://arxiv.org/abs/2606.19826) (arXiv:2606.19826, juin 2026).

## 1. Le problème, et pourquoi ce papier

Le diagnostic du papier décrit notre régression connue : comme les modèles partagent leurs données
d'entraînement, **leurs erreurs sont corrélées**. L'agrégat ne corrige donc pas le bruit, il l'amplifie —
une minorité correcte se fait écraser par une majorité qui se trompe *ensemble*. Chez nous, ça s'est
manifesté par un faux fait accepté par le consensus.

Deux résultats du papier survivent indépendamment de son implémentation, et cadrent tout ce design :

- **« Flip safety, not recovery volume, determines intervention value »** — la précision du renversement
  prime sur le nombre de cas rattrapés. Un renversement à tort coûte plus qu'un rattrapage manqué.
- **Le baseline LLM-as-Judge rend un Net Gain négatif**, malgré un meilleur rappel. Autrement dit,
  l'implémentation évidente (« demander à un LLM si la minorité avait raison ») est mesurée comme
  **nuisible**. On ne la fait pas.

Le papier atteint 81,2 % de Flip Precision avec un LightGBM entraîné sur des logs de débat annotés.

## 2. Ce qu'on a, ce qu'on n'a pas

Trois écarts avec le cadre du papier, à énoncer avant de concevoir :

| Le papier suppose | Chez nous |
|---|---|
| Un log de débat multi-tours (qui révise, quand, sous quelle pression) | Un tour unique de votes indépendants, sans révision ni visibilité mutuelle |
| Un corpus annoté (la minorité avait-elle raison ?) | Aucun label |
| LightGBM | Absent des requirements ; `scikit-learn 1.9.0` est déjà là et son gradient boosting fait le même travail |

**Ce design est donc un transfert de la méthode, pas une réimplémentation.** Deux transferts sont
assumés et documentés ici :

1. Le papier opère sur un **vote majoritaire discret**. Notre chemin vivant agrège par **moyenne
   pondérée** (gating MoE) avec un seuil à 0,70. Le mécanisme diffère, le mode de panne est le même :
   l'agrégat noie un dissident correct.
2. Le classifieur entraîné est remplacé **au départ** par une règle explicite, derrière la même
   interface (§7).

### Cible : le chemin vivant, pas le chemin mort

`SwarmConsensusOrchestrator` expose deux chemins :

- **`propose_fact()`** — vote majoritaire brut (`positive_votes > n/2` au seuil 0,6). C'est la cible
  littérale du papier… mais il n'a **aucun appelant en production**, seulement des tests. On n'y touche pas.
- **`get_paxos_diagnostics()`** — moyenne pondérée, seuil 0,70. **C'est le chemin vivant** : appelé par
  l'endpoint Swarm Lab (`api/labs/singularity.py`), et facturé en Bx (`singularity_mid`).

Le sentinel se branche donc sur `get_paxos_diagnostics()`.

## 3. Architecture

Module neuf, `backend/core/domain/services/swarm/minority_sentinel.py`. On ne greffe pas dans
`swarm_consensus.py`, déjà à 451 lignes. Cinq unités à frontière nette :

| Unité | Rôle | Dépend de |
|---|---|---|
| `DebateTrace` | Structure de log : votes du tour 1, votes révisés du tour 2, poids, agents | rien (dataclass pure) |
| `RevisionRound` | Le 2ᵉ appel LLM : les agents voient le décompte et peuvent réviser | moteur d'inférence |
| `DebateFingerprint` | Extraction des features depuis une `DebateTrace` | `DebateTrace` (fonction pure) |
| `FlipDecider` (protocole) + `RuleBasedDecider` | Décide s'il faut renverser | `DebateFingerprint` |
| `SentinelJournal` | Journalise (empreinte, verdict, décision) en JSONL | système de fichiers |

`DebateFingerprint` et `RuleBasedDecider` sont des **fonctions pures** : testables sans moteur, sans
réseau, sans horloge.

## 4. Flux

```text
get_paxos_diagnostics(fact, media)
  │
  ├─ Tour 1 — appel MoE existant (poids + votes en une passe)   [inchangé]
  ├─ Consensus pondéré + verdict au seuil 0,70                  [inchangé]
  │
  ├─ acceptation à marge fine ? ── non ──► verdict inchangé, pas de tour 2, pas de coût
  │       │ oui
  │       ▼
  ├─ Tour 2 — RevisionRound : les agents voient le décompte, révisent ou tiennent
  ├─ DebateFingerprint(trace)
  ├─ FlipDecider.should_flip(fingerprint, verdict)
  ├─ SentinelJournal.record(...)                                [toujours, même sans flip]
  │
  └─ verdict éventuellement renversé + bloc `sentinel` dans la réponse
```

**Le tour 2 ne part que si le verdict est une acceptation à marge fine** — `0 ≤ score − 0,70 ≤ MARGIN_BAND`.
Le déclencheur est **unilatéral**, et il doit l'être : la règle ne renverse jamais un rejet (§6, clause 1),
donc lancer un tour 2 sur un rejet serait payer un appel LLM pour une décision impossible. Un consensus
franc (0,95) ou un rejet (0,30) gardent exactement le coût d'aujourd'hui.

Conséquence assumée : le journal ne contiendra **que des acceptations à marge fine**. Le futur corpus
d'entraînement sera donc biaisé vers cette tranche — c'est précisément la tranche où le classifieur devra
décider, mais il faudra s'en souvenir au moment de l'entraînement plutôt que de le découvrir alors.

## 5. Le tour de révision

Un appel, tous les agents en une passe (même forme que le MoE existant, pour ne pas doubler la latence
agent par agent). Le prompt donne à chaque agent : le fait, son rôle, **son propre vote du tour 1**, et
le **décompte agrégé** (score de consensus, sans nommer qui a voté quoi — on veut mesurer la pression du
groupe, pas déclencher des alliances).

Chaque agent rend un vote révisé dans `[0, 1]`. Un agent peut tenir sa position à l'identique.

### Repli — corrigé le 2026-08-06 après revue

> **La première version de ce paragraphe contenait une erreur qui inversait la propriété de sûreté du
> composant.** Elle disait : « toute défaillance fait retomber le vote révisé sur celui du tour 1 ; une
> trace où tous les agents ont tenu est indistinguable d'une trace sans tour 2 — et c'est le
> comportement voulu ». La seconde moitié est fausse. Recopier les votes du tour 1 donne `drift = 0`
> pour tout le monde, donc « **il a tenu sa position** », donc **renversement**. Un simple timeout du
> brain suffisait à transformer une acceptation en rejet, silencieusement, sur un endpoint facturé.
> Le scénario de panne était strictement indiscernable du scénario nominal.

Le repli doit donc **distinguer trois situations**, et non deux :

| Situation | Ce que rend `run_revision_round` | Effet |
|---|---|---|
| Le tour 2 n'a pas eu lieu (moteur absent, appel en échec, réponse inexploitable) | `None` | `review()` rend `triggered=False` : aucun renversement possible |
| Le tour 2 a eu lieu, réponse partielle | dict des agents ayant répondu | Les agents absents gardent leur vote du tour 1, **mais ne comptent pas comme ayant tenu** |
| Le tour 2 a eu lieu, réponse complète | dict de tous les agents | Cas nominal |

Pour que la deuxième ligne soit tenable, l'information « cet agent a-t-il réellement revoté ? » doit
exister dans les données, pas seulement à la frontière : `AgentVote` porte un champ `revised: bool`,
vrai uniquement si l'agent figure dans la réponse du tour 2. `extract_fingerprint` n'accepte comme
dissident constant qu'un agent dont `revised` est vrai.

**L'invariant, réénoncé** : le sentinel ne renverse que sur un signal de révision **observé**. L'absence
de signal n'est jamais un signal.

## 6. L'empreinte et la règle

### Features extraites de la trace

| Feature | Définition |
|---|---|
| `margin` | `score_consensus − 0,70` (signé) |
| `minority_size` | Nombre d'agents éligibles dont le vote s'oppose au verdict |
| `minority_confidence` | Confiance moyenne de ces agents dans leur opposition |
| `minority_relevance` | Poids de routage moyen de ces agents (un dissident expert du domaine pèse plus qu'un hors-sujet) |
| `revision_churn` | Proportion d'agents ayant changé de vote entre les deux tours |
| `conformity` | Proportion des dissidents du tour 1 qui se sont ralliés au tour 2 |
| `held_dissent` | Existe-t-il un dissident **pertinent** qui a **tenu** sa position ? |

« Tenir sa position » se définit précisément — **trois conditions, pas deux** (la troisième ajoutée le
2026-08-06, cf. §5) : l'agent a **réellement revoté** au tour 2 (`revised` vrai), il **s'oppose toujours**
au verdict, **et** sa confiance dans cette opposition n'a pas faibli de plus de `DRIFT_TOLERANCE`.

La première condition n'est pas une formalité : sans elle, un agent absent de la réponse du tour 2
garderait son vote du tour 1, afficherait un `drift` de zéro, et serait compté comme ayant tenu — alors
qu'il n'a rien dit. Un agent qui s'oppose encore mais dont la conviction s'effondre a, lui, cédé à la
pression du groupe sans le dire ; il ne compte pas davantage.

`conformity` est le signal de sycophancie : un dissident qui se rallie après avoir vu le décompte
n'apporte pas d'information. Celui qui tient sous pression, si.

### L'Avocat du Diable est exclu du calcul de minorité

Il dissent **par construction** (`hit: 0.4`, `miss: 0.35`, et −0,3 sur le vote de repli). L'inclure
ferait sonner le sentinel à presque chaque consensus, ce qui détruirait précisément la Flip Precision
que le papier désigne comme la seule métrique qui compte.

C'est le second papier qui tranche : un pair hétérogène **honnête** réduit fortement les révisions
nuisibles, un pair **adverse** inverse le gain. L'Avocat du Diable est structurellement le second.
Son vote reste **tracé et journalisé** — il n'est simplement pas comptabilisé comme minorité crédible,
ni au tour 1 ni au tour 2. Le code existant le traite déjà à part (poids fixe 0,15, hors routage) ;
cette exclusion prolonge une décision déjà prise.

### La règle v1

Renverse **uniquement** si les quatre clauses sont vraies :

1. **Le verdict est une ACCEPTATION.** On ne renverse jamais un rejet. Asymétrie assumée : un faux
   accept écrit dans le graphe de connaissances et s'y propage ; un faux rejet ne coûte qu'une
   proposition perdue. C'est la traduction directe de « flip safety », et ça vise notre régression réelle.
2. **La marge est fine** — `0 ≤ margin ≤ MARGIN_BAND`.
3. **Il existe un dissident pertinent et confiant** — `minority_relevance ≥ RELEVANCE_MIN` et
   `minority_confidence ≥ CONFIDENCE_MIN`.
4. **Ce dissident a tenu au tour 2** — `held_dissent`.

Les seuils sont des constantes nommées du module, pas des littéraux dispersés :

| Constante | Départ | Pourquoi cette valeur |
|---|---|---|
| `MARGIN_BAND` | `0.08` | Bande `[0,70 ; 0,78]`. Au-delà, la majorité est trop nette pour qu'un dissident isolé la renverse. |
| `RELEVANCE_MIN` | `0.55` | Nettement au-dessus du plancher de routage (`0,20`) : exige un expert que le routeur a jugé pertinent, pas un hors-sujet. |
| `CONFIDENCE_MIN` | `0.70` | Symétrique du seuil d'acceptation : on exige du dissident la même force de conviction que du consensus qu'il conteste. |
| `DRIFT_TOLERANCE` | `0.10` | Une érosion au-delà d'un dixième entre les deux tours vaut ralliement. |

Valeurs de départ délibérément strictes — elles privilégient la précision sur le rappel, comme le papier
l'impose. Elles se régleront sur le journal, pas à l'intuition.

## 7. Journal et chemin vers le classifieur entraîné

`SentinelJournal` écrit une ligne JSONL par consensus **ayant déclenché un tour 2** : empreinte complète,
verdict d'origine, décision du sentinel, horodatage, hash du fait. C'est le corpus d'entraînement qui
manque aujourd'hui — il se constitue en produisant de la valeur, sans travail dédié.

Chaque ligne porte **deux** champs distincts pour la décision : `flipped` (le renversement a-t-il été
appliqué) et `would_flip` (le décideur l'a-t-il voulu). En mode `shadow`, `flipped` vaut toujours
`false` ; sans `would_flip`, le corpus ne dirait même pas combien de fois la règle v1 aurait renversé —
et le passage à `active` prévu au §8 resterait indécidable sur données. Ajouté le 2026-08-16.

`FlipDecider` est un `Protocol` à une méthode. Quand le journal contiendra assez de cas **annotés**, un
`TrainedDecider` (gradient boosting `scikit-learn`, déjà dans `requirements-web`) prendra sa place.

> **Correction du 2026-08-06 (revue finale).** Ce paragraphe promettait une substitution « sans que
> `swarm_consensus.py` ni l'endpoint ne changent d'une ligne ». C'est faux tel que câblé :
> `SwarmConsensusOrchestrator.__init__` construit `MinoritySentinel(inference_engine)` sans passer de
> décideur, et le conteneur d'injection ne fournit que `agent_names` et `inference_engine`. Substituer
> exige donc **une ligne** dans `swarm_consensus.py`, ou de câbler le décideur jusqu'au conteneur.
> La *signature* du `Protocol` est bien substituable ; c'est le câblage qui ne l'est pas encore.
>
> Second point à connaître avant d'entraîner : la porte de coût de `review()` importe `MARGIN_MIN` et
> `MARGIN_BAND` **du décideur v1**. Un décideur entraîné ne verra donc jamais un cas hors de la bande
> `[0 ; 0,08]`, quelles que soient ses propres bornes. C'est défendable — la bande est un choix de coût,
> pas de règle — mais ça doit être décidé, pas subi.

**Ce que ce spec ne couvre pas** : la procédure d'annotation. Sans labels, pas d'entraînement — c'est un
chantier distinct, à ouvrir quand le corpus aura du volume.

> **Mise à jour du 2026-08-16 — le corpus de production est ÉPHÉMÈRE.** Le chemin du journal est
> configurable depuis le 2026-08-06 (`SWARM_SENTINEL_JOURNAL`), et le déploiement le pose enfin :
> `--update-env-vars=…,SWARM_SENTINEL_JOURNAL=/tmp/swarm_sentinel.jsonl` dans `ci.yml`. Le journal
> **écrit** donc désormais en production, là où il ne produisait rien.
>
> Mais `/tmp` sur Cloud Run est un tmpfs **en RAM**, attaché à l'instance : chaque scale-down (donc,
> à ce niveau de trafic, en pratique chaque période creuse) détruit le fichier, et deux instances
> concurrentes tiennent deux journaux disjoints qui ne se rejoignent jamais. Ce corpus est exploitable
> pour *inspecter* le comportement du sentinel sur une instance vivante ; il **ne constitue pas** le
> corpus d'entraînement durable que promet cette section.
>
> Ce §7 reste donc **ouvert**. Le rendre vrai demande une destination qui survive au conteneur —
> écriture vers GCS (`gs://…`) depuis `SentinelJournal`, ou envoi des mêmes lignes vers Cloud Logging
> puis un sink BigQuery. Tant que ce choix n'est pas fait, ne pas parler du journal de production comme
> d'un jeu de données.

> **Avertissement pour le futur `TrainedDecider`.** `minority_size`, `minority_confidence` et
> `minority_relevance` sont calculées **sans filtrer sur `revised`** : un agent absent du tour 2 y compte
> avec son vote replié du tour 1, comme s'il avait effectivement tenu sa position. `RuleBasedDecider` ne
> lit aucune de ces trois features, donc c'est inerte aujourd'hui — mais un décideur entraîné qui les
> consommerait brutes réintroduirait le silence comme signal, exactement le défaut critique que §5 vient
> de corriger (une panne du tour de révision ne doit jamais se lire comme « la minorité a tenu bon »). À
> traiter avant tout entraînement : filtrer sur `revised`, ou refaire porter ces trois features sur les
> seuls votes effectivement révisés.

## 8. Configuration et sécurité d'exécution

| Variable | Valeurs | Défaut |
|---|---|---|
| `SWARM_SENTINEL_MODE` | `off` / `shadow` / `active` | `shadow` |
| `SWARM_SENTINEL_JOURNAL` | chemin du fichier JSONL | `data/mlops/datasets/swarm_sentinel.jsonl` |

Le défaut de `SWARM_SENTINEL_JOURNAL` est relatif au CWD du processus : correct en local, inutilisable
sur le système de fichiers en lecture seule de Cloud Run. La prod le pose à `/tmp/swarm_sentinel.jsonl`
(cf. `ci.yml`) — **avec la réserve d'éphémérité du §7**.

> **Défaut révisé le 2026-08-06.** Il valait `active`. La revue a montré que le journal censé justifier
> les seuils (§7) écrit dans un chemin relatif au CWD, donc **n'écrira rien sur le système de fichiers
> en lecture seule de Cloud Run** — l'exception est avalée par conception. Mettre en production un
> composant qui renverse des verdicts facturés *sans* que les données censées valider sa règle
> s'accumulent était intenable. `shadow` calcule et trace ; le passage à `active` devient une décision
> prise sur des données, ce que le papier exige (« flip safety »). Deux préalables à ce passage :
> réparer le chemin du journal, et afficher le bloc `sentinel` dans le Swarm Lab.
>
> **État au 2026-08-16.** Le second préalable est levé : le Swarm Lab affiche le bloc `sentinel`.
> Le premier ne l'est qu'à moitié — le journal écrit enfin en production, mais dans un `/tmp`
> éphémère (cf. §7), ce qui ne produit toujours pas la série de données sur laquelle fonder le
> passage à `active`. **Le défaut reste `shadow`.**

- `off` — aucun tour 2, aucun coût, comportement strictement identique à aujourd'hui.
- `shadow` — tour 2, empreinte et journal, mais le verdict **n'est jamais renversé**.
- `active` — le renversement s'applique.

**Le sentinel ne peut pas casser le consensus.** Toute exception dans le tour 2, l'empreinte, la règle ou
le journal est capturée, journalisée, et laisse le **verdict d'origine** intact. Le repli est le
comportement d'aujourd'hui, jamais une erreur remontée à l'appelant.

Le bloc `sentinel` de la réponse est **toujours présent** quand un tour 2 a eu lieu (avec
`flipped: true|false` et l'empreinte), pour que le Swarm Lab puisse l'afficher : un renversement
silencieux serait indéfendable sur une action facturée.

## 9. Tests

En TDD, du pur vers l'intégré :

1. **Empreinte** (pure, table-driven) : minorité vide, minorité unanime, dissident hors-sujet vs expert
   du domaine, churn nul, conformité totale.
2. **Exclusion de l'Avocat du Diable** : un test prouve qu'une trace où il est le **seul** opposant ne
   produit **jamais** de renversement — quelles que soient sa confiance et sa constance.
3. **Règle** : chaque clause testée en isolation (les trois autres satisfaites), puis la conjonction.
   Un test par « presque-cas » qui ne doit pas renverser.
4. **Asymétrie** : un rejet, même avec un dissident pertinent qui tient, n'est jamais renversé.
5. **Tour de révision** (moteur bouchonné) : le prompt contient bien le décompte ; une réponse illisible
   fait retomber sur les votes du tour 1 ; un agent absent de la réponse aussi.
6. **Déclenchement** : score franc → aucun appel au moteur (vérifié par compteur d'appels).
7. **Modes** : `off` ne fait aucun appel ; `shadow` journalise sans renverser ; `active` renverse.
8. **Intégration** `get_paxos_diagnostics` : le scénario de la régression (faux fait accepté de justesse,
   avec un expert du domaine confiant qui tient) est renversé ; les scénarios voisins ne le sont pas.
9. **Non-régression** : les 6 tests existants de `test_quantum_swarm.py` passent sans modification.

## 10. Hors périmètre

- **`propose_fact()`** — code mort (aucun appelant en production). Non modifié. À signaler dans
  `TODO.md` comme candidat à suppression, dans un chantier séparé.
- **L'entraînement du classifieur** — pas de labels (§7).
- **`self_play_debate_service.py`** — autre sous-système (génération de dataset DPO, Pro/Anti/Juge en un
  tour). Non touché.
- **Le réglage fin des seuils** — valeurs de départ strictes ; l'ajustement se fera sur les données du
  journal, pas dans ce chantier.
