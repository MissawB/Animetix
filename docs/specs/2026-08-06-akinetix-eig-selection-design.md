# Akinetix — Sélection de question par gain d'information attendu (EIG)

Date : 2026-08-06
Statut : approuvé (design validé en session)
Référence : TODO.md « Akinetix : choisir la question par gain d'information, au lieu d'agrandir le pool » — inspiré de BED-LLM (arXiv:2508.21184).

## Contexte et problème

La variété des questions d'Akinetix est bornée par les données (pool 23 → 400 via les
tags ; studios, thèmes et granularité fine restent creux). Ce chantier attaque la limite
par l'algorithme : à pool constant, choisir à chaque tour la question la plus
discriminante.

Point levé avant chiffrage : **BED-LLM est inference-only** (« deployment-time methods
avoid the cost and difficulty of finetuning an LLM altogether ») — c'est un chantier
applicatif, pas un chantier GPU. Sa recette complète coûte toutefois ~5-6 appels LLM par
tour. Or l'espace d'hypothèses d'Akinetix est **fini et connu** (catalogue + matrice
d'attributs) : le gain d'information attendu peut se calculer **exactement, sans LLM**,
sous le modèle de vraisemblance déjà utilisé par le posterior. C'est le principe du
papier appliqué à un espace fermé — 100 % CPU, compatible avec la contrainte
« akinetix classic reste AllowAny/CPU ».

## État actuel (constats d'exploration)

- `AkinetixEngine._propose_classical_question` (`akinetix_engine.py:314-360`) :
  heuristique d'équilibre `gain = 1 − |p_yes − 0,5|·2`, calculée sur les **200 premiers
  attributs seulement**, puis tiebreak `CFRGameSolver` dont les utilités sont un hash de
  longueur de chaîne (`cfr_game_solver.py:131-141`) — effectivement du bruit.
- Le moteur maintient déjà un posterior bayésien complet (`_update_classical_probs`,
  `akinetix_engine.py:238-264`) avec vraisemblances bruitées :
  yes = (0.9, 0.1), no = (0.1, 0.9), probably = (0.75, 0.25), probably_not = (0.25, 0.75),
  dont_know = (0.5, 0.5).
- Aucun LLM au runtime dans akinetix ; le pool d'attributs est dérivé du catalogue à
  chaque appel (6 espaces de noms : fine/genre/tag/studio/theme/era).

## Périmètre retenu

**EIG exact CPU dans le moteur classique uniquement.** Le mode expert/RL et une éventuelle
recette BED-LLM avec appels au brain sont hors périmètre. Le tiebreak CFR est **retiré du
chemin de sélection** ; `CFRGameSolver` et le endpoint démo cognition restent intacts.

## Design

### Nouveau module : `backend/core/domain/services/akinetix/eig.py`

Fonctions pures, sans état, `numpy`/stdlib uniquement :

1. `attribute_aggregates(probs, attr_to_indices)` — une passe sur la matrice
   item→attributs ; pour chaque attribut A : masse postérieure `m = Σ_{i∈A} pᵢ` et
   contribution d'entropie partielle `H_A = −Σ_{i∈A} pᵢ log pᵢ`.
2. `expected_information_gain(m, h_a, h_total, p_tp=0.9, p_fp=0.1)` — forme fermée,
   O(1) par attribut :
   - `P(oui) = p_tp·m + p_fp·(1−m)` ; `P(non) = 1 − P(oui)` ;
   - `H(post|oui) = (p_tp/Z)·(H_A − m·log(p_tp/Z)) + (p_fp/Z)·(H_¬A − (1−m)·log(p_fp/Z))`
     avec `Z = P(oui)`, `H_¬A = h_total − h_a` (symétrique pour « non ») ;
   - `EIG = H(prior) − [P(oui)·H(post|oui) + P(non)·H(post|non)]`.
   Les constantes de bruit (0.9/0.1) sont **partagées** avec la table de vraisemblance de
   `_update_classical_probs` (une seule source de vérité, constante de module) : le modèle
   qui sélectionne est le modèle qui met à jour.
   Pour le scoring, les réponses sont modélisées en binaire oui/non ; les réponses
   intermédiaires (probably, dont_know) restent gérées par la mise à jour du posterior,
   inchangée.
3. `select_question(scores, rng, band=0.9)` — pas d'argmax pur (sinon la première
   question de chaque partie serait identique) : tirage uniforme parmi les attributs dont
   `EIG ≥ band × EIG_max`. C'est la source de variété à pool constant. `rng` injectable
   (tests déterministes) ; `band` constante de module.

Comme le scoring est O(1) par attribut après la passe d'agrégation, **tout le pool est
scoré** : la troncature `[:200]` disparaît.

### Modifications du moteur

- `_propose_classical_question` : construit `attr_to_indices` sur tous les candidats non
  posés (logique existante conservée), délègue à `eig.py`, retourne l'attribut choisi.
  Attributs déjà posés exclus, comme aujourd'hui.
- Suppression de `cfr_solver` dans `AkinetixEngine.__init__`, de
  `AkinetixEngine.get_next_question`, et du câblage `cfr_solver=` dans
  `containers/core_services.py` (le provider `cfr_game_solver` reste, consommé par le
  endpoint démo cognition).
- Inchangés : posterior et table à 5 réponses, `_compute_confidence`, conditions d'arrêt
  (0.8 / 5 / 25 tours), difficulté (tranches de catalogue), `QuestionFormatter`, API,
  sérialiseurs, frontend. **Zéro impact contrat.**

### Gestion d'erreur

Mêmes fallbacks qu'aujourd'hui : aucun candidat restant → `None` ; dérive de taille du
pool → reset uniforme existant. Posterior dégénéré (masse quasi nulle d'un côté) : la
forme fermée est protégée par des gardes `log` (epsilon) ; un attribut possédé par tous
ou aucun a un EIG ≈ 0 et n'est donc jamais choisi tant qu'un attribut discriminant existe.

## Tests

TDD sur `eig.py` :
- split parfait 50/50 sous posterior uniforme → EIG maximal du pool ;
- attribut possédé par tous / par aucun → EIG ≈ 0 ;
- le bruit (p_tp < 1) réduit l'EIG vs le cas sans bruit ;
- cohérence : EIG ≥ 0 ; agrégats corrects sur un mini-catalogue synthétique ;
- bande de quasi-optimaux : avec seed fixé, le tirage reste dans la bande.

Adaptation des tests existants : `test_akinetix_engine.py`, `test_classical_akinetix.py`
(sélection : le moteur choisit désormais un attribut de la bande EIG max) ;
`test_akinetix_cfr.py` : seuls les tests du solver isolé subsistent, les tests
d'intégration moteur+CFR sont supprimés.

## Mesure du gain

`backend/scripts/benchmark_akinetix_eig.py` : simule N parties complètes (cible tirée du
catalogue, oracle répondant avec le bruit du modèle), compare le nombre moyen de tours
pour deviner et le taux de réussite ≤ 25 tours, ancienne heuristique vs EIG. Script
hors CI (non déterministe par nature) ; résultat consigné dans le commit final.

> **Remplacé le 2026-08-09.** Ce script tournait sur un catalogue **synthétique** dont
> les attributs étaient tirés indépendamment, et ne conduisait aucun test statistique —
> l'écart qu'il rapportait n'était pas distinguable du bruit. Il a été remplacé par
> `scripts/benchmark/akinetix_eig/`, qui tourne sur le catalogue servi et conclut par des
> tests appariés. Voir [`2026-08-09-akinetix-eig-prod-benchmark-design.md`](2026-08-09-akinetix-eig-prod-benchmark-design.md)
> et le rapport [`docs/analysis/2026-08-09-akinetix-eig-prod-benchmark.md`](../analysis/2026-08-09-akinetix-eig-prod-benchmark.md).

## Hors périmètre

- Mode RL/expert (`akinetix_rl_*`) — y compris le fait que ses vues facturent des Berrix
  en exécutant le chemin classique (dette séparée, à consigner au TODO).
- Recette BED-LLM complète avec LLM (échantillonnage d'hypothèses ouvert) — pertinente
  seulement si l'espace d'hypothèses devient ouvert.
- Enrichissement des données (studios/thèmes/fine creux) — le TODO l'écarte explicitement.
