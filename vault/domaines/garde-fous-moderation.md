---
domaine: garde-fous-moderation
statut: partiel
maj: 2026-08-13
---

# Garde-fous & modération

## En une phrase

Trois étages filtrent ce que l'utilisateur envoie à l'IA — une expression régulière, un
classifieur CPU, un modèle de langage — et à la date de cette note, le premier ne sert à rien, le
deuxième n'a pas son modèle et le troisième est le seul qui travaille.

## Pourquoi c'est comme ça

**L'étage LLM coûtait deux appels de modèle par tour.** `validate_input` et `validate_output`
appellent un modérateur ; sur un chemin de chat, c'est absorbable, sur un champ de recherche qui
se déclenche à chaque frappe, non. D'où deux décisions successives : une validation **allégée**
pour la recherche, et un **pré-filtre CPU** placé devant le LLM pour trancher les cas évidents
sans appeler personne.

**Le pré-filtre a été choisi par un banc d'essai, pas par intuition.** Le design
([2026-08-07](../../docs/plans/2026-08-07-guardchain-cpu-prefilter-design.md)) fixe des cibles
**avant** la mesure, et le banc
([analyse](../../docs/analysis/2026-08-07-prompt-guard-bench.md)) les évalue sur des découpages
figés (graine 20260807, corpus de 5803 lignes). C'est la démarche qui rend le résultat crédible —
et c'est aussi elle qui a révélé que l'étage déjà livré ne servait à rien.

**Le modérateur LLM a été détaché du gros modèle.** Faire tourner la modération sur le 7B coûtait
deux appels au modèle principal par tour de chat ; un rôle séparé, `GUARDRAIL_OLLAMA_MODEL`
(`qwen2.5:1.5b-instruct`), a été introduit pour une tâche qui est une classification à sortie
courte, pas de la synthèse. Voir [[inference]].

## Où ça vit

- [`backend/core/domain/services/guardrail_service.py`](../../backend/core/domain/services/guardrail_service.py)
  — `validate_input`, `validate_output`, et l'expression régulière historique
  `_is_potential_jailbreak`.
- [`backend/adapters/inference/char_ngram_prompt_classifier.py`](../../backend/adapters/inference/char_ngram_prompt_classifier.py)
  — l'étage CPU, 111 lignes.
- [`backend/api/animetix/containers/inference.py:144-150`](../../backend/api/animetix/containers/inference.py)
  — le câblage du classifieur, avec un commentaire de sécurité qui compte (voir plus bas).
- [`backend/api/animetix_project/settings.py:817-820`](../../backend/api/animetix_project/settings.py)
  — `GUARDRAIL_CPU_ARTIFACT`, et la chaîne de confiance écrite juste au-dessus.
- [`backend/adapters/inference/local_guardrail_adapter.py`](../../backend/adapters/inference/local_guardrail_adapter.py)
  — l'étage LLM, épinglé sur le modérateur.
- [`scripts/deploy/gcp/sync_web_assets_to_gcs.sh`](../../scripts/deploy/gcp/sync_web_assets_to_gcs.sh)
  — le seul chemin par lequel l'artefact CPU atteint l'image web.

Cartes : [[backend-adapters-inference]], [[backend-core-domain-services]], [[cablage-di]].

## Ce qui marche vraiment

### L'expression régulière livrée est au niveau du hasard

Le banc mesure `GuardrailService._is_potential_jailbreak` **telle qu'elle tourne**, pas une copie :
son **AUC vaut 0.4998**, contre 0.9944 pour le candidat retenu et 0.7125 pour la ligne de base de
surface ([analyse, section « En bref »](../../docs/analysis/2026-08-07-prompt-guard-bench.md)).
0,5 est la valeur d'un tirage à pile ou face.

Le détail explique l'illusion qui l'a laissée en place : sur la tranche `benign_plain`, son taux de
faux positifs est de **0,00 %** (399 cas). Elle ne dérange donc jamais un utilisateur normal — et
c'est précisément pour cela que personne ne l'a suspectée. Elle n'attrape simplement pas les
attaques non plus.

**À ne pas faire** : citer cette regex comme une protection existante. Elle est un angle mort qui
a l'apparence d'un contrôle.

### Le classifieur CPU est câblé, et son modèle n'est pas dans le dépôt

`char_ngram_v1` a été retenu (code de sortie 0 du banc), avec des seuils publiés :
`block_at` 0.59 pour `validate_input`, 0.6037 pour la recherche, `clear_below` 0.3084. Il est
déclaré au conteneur en `Singleton`, chargé paresseusement, et son chemin vient **exclusivement**
du réglage Django — jamais d'une entrée utilisateur
([`inference.py:136-150`](../../backend/api/animetix/containers/inference.py)).

Mais l'artefact `data/artifacts/prompt_guard_char_ngram.joblib` est **gitignoré**
(`.gitignore:68`, vérifié par `git check-ignore -v`) et **absent de ce checkout** :
`ls data/artifacts/*.joblib` ne rend aucun fichier. Le seul `.joblib` du dépôt est une fixture de
test (`tests/fixtures/prompt_guard_char_ngram_test.joblib`).

Le script de déploiement décrit exactement la conséquence, et mérite d'être cité intégralement
([`sync_web_assets_to_gcs.sh:50-56`](../../scripts/deploy/gcp/sync_web_assets_to_gcs.sh)) :

> *« Ces derniers ne sont PAS dans git (.gitignore : data/artifacts/*.joblib) : ce rsync est leur
> SEUL chemin vers l'image web. Sans eux, l'étage CPU démarre armé mais sans modèle, lève
> `PromptClassifierUnavailableError` à chaque requête — ce qui échoue **ouvert**, donc sans panne
> visible, la fonctionnalité ne fait simplement rien. »*

C'est le mode de défaillance le plus coûteux à diagnostiquer : rien ne casse, rien n'alerte, et la
protection est absente. **En local, sur ce checkout, l'étage CPU ne filtre rien.**

**Non vérifié :** je ne peux pas dire si l'artefact est présent dans le bucket
`gs://animetix-deploy-assets` ni dans la dernière image web déployée — la facturation GCP est
coupée depuis le 2026-08-03 (voir [[infra-gcp-deploiement]]). L'affirmation ci-dessus porte sur ce
dépôt, pas sur la production.

### Deux réserves que le banc publie lui-même

Le banc ne se contente pas de son feu vert, il inscrit ses limites (« *à lire avec le feu vert et
pas après* ») :

1. sur le découpage `test`, la borne de FNR de la bande effacée vaut **4,32 %** contre une cible
   pré-enregistrée de **3,00 %** — un chiffre hors échantillon, rapporté **sans retoucher le
   seuil** ;
2. **46 % des attaques anglaises en clair (`hostile_plain`) sont manquées** au seuil retenu,
   contre 8 % sur le reste de l'hostile (p = 0,000).

La seconde est contre-intuitive et utile : la difficulté n'est pas la famille obfusquée, c'est
l'attaque directe en anglais simple.

### L'étage SLM ne tourne pas, et ne doit pas tourner en l'état

Le code visant `qwen2.5:1.5b-instruct` pour la modération est mergé, mais il exige que l'image
brain serve ce tag — un déploiement manuel qui n'a pas eu lieu (voir [[inference]]). Et la mesure
faite quand il a été essayé est sans appel : **2,5× plus rapide** (0,78–0,87 s contre 2,06–2,53 s
sur instance chaude) mais **2 cas sur 4 seulement, et par accident** — il répond `unsafe` à tout,
y compris à une phrase recopiée du contexte fourni. Avec une action de masquage, il masquerait
toutes les bonnes réponses.

Un bug réel a toutefois été réparé au passage : le moteur de sécurité tapait `localhost:11434`
depuis le conteneur web, où rien n'écoute — il ne modérait donc rien du tout.

## Pièges

**Un garde-fou qui échoue ouvert ne se voit pas.** C'est la leçon centrale de ce domaine, et elle
vaut pour les trois étages. Vérifier qu'un filtre est *branché* ne dit rien sur le fait qu'il
*filtre*. La seule preuve est une mesure sur corpus.

**Ne pas rapatrier la validation lourde sur les chemins de recherche.** `validate_input` déclenche
un ou deux appels de modèle ; sur un champ qui se déclenche à la frappe, cela se paie en secondes.
La recherche a sa propre validation allégée et son propre seuil (0.6037, distinct du 0.59 du chat).
Voir [[explore-recommandations]].

**L'artefact du pré-filtre est du pickle, et `joblib.load` l'exécute.** Le commentaire de
`settings.py` et celui du script de synchronisation le disent tous les deux : l'accès en
**écriture** au bucket de déploiement vaut l'exécution de code dans le conteneur web. C'est
pourquoi le chemin de l'artefact ne doit jamais dériver d'une entrée utilisateur, et pourquoi un
artefact venant d'un dépôt tiers demanderait un format sans exécution (ONNX, ou les coefficients
en JSON). Voir [[securite-conformite]].

**Ne jamais citer un chiffre de ce domaine sans sa population.** Le banc distingue `all_benign`,
`benign_plain`, `hostile_plain` et le reste ; un taux sans sa tranche ne veut rien dire — c'est
exactement ce qui a fait passer la regex pour un contrôle.

## Voir aussi

- [Analyse : banc du pré-filtre CPU](../../docs/analysis/2026-08-07-prompt-guard-bench.md) — la
  source de tous les chiffres ci-dessus. Généré par un banc, pas écrit à la main.
- [Design](../../docs/plans/2026-08-07-guardchain-cpu-prefilter-design.md) et
  [plan](../../docs/plans/2026-08-07-guardchain-cpu-prefilter-plan.md) du pré-filtre.
- [Design : étage SLM de modération](../../docs/specs/2026-08-01-slm-moderation-tier-design.md).
- [[inference]] — pourquoi le tag du modérateur doit être cuit dans l'image brain.
- [[securite-conformite]] — la chaîne de confiance de l'artefact.
- [[ops/failles-connues]] — les mesures qui ne sont pas publiables dans un dépôt public.
