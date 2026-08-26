---
domaine: inference
statut: partiel
maj: 2026-08-11
---

# Inférence

## En une phrase

Toute demande d'IA du projet — écrire un texte, décrire une image, cloner une voix, ranger des
documents par pertinence — passe par un seul objet qui essaie une liste de moteurs dans l'ordre
et rend la réponse du premier qui sert vraiment.

## Pourquoi c'est comme ça

Le projet ne dépend d'aucun fournisseur d'IA en particulier. Il définit un **port** —
[`InferencePort`](../../backend/core/ports/inference_port.py), **35 méthodes publiques** au
2026-08-11, réparties en quatre modalités (`TextInferencePort` 10, `VisionInferencePort` 19,
`AudioInferencePort` 3, `Spatial3DInferencePort` 2, plus `health_check`) — et chaque moteur (Ollama local, l'API « brain » maison,
Gemini, des poids Transformers chargés en mémoire) en est une implémentation. Le
`FallbackInferenceAdapter` implémente ce même port et ne fait qu'une chose : déléguer.

Trois décisions structurent le reste.

**La chaîne dépend de la machine sur laquelle on tourne.** `build_inference_chain`
([`containers/inference.py:42-68`](../../backend/api/animetix/containers/inference.py)) rend six
moteurs en développement et **deux seulement** en production. La raison est écrite dans
[`inference_config.py:56-72`](../../backend/core/utils/inference_config.py) : le conteneur web
Cloud Run a 4 Gio ; un adaptateur local tire un modèle de 3 milliards de paramètres par
`from_pretrained` au premier `generate()`, dépasse la limite, se fait tuer par l'OOM killer en
plein milieu d'une requête — ce que Cloud Run rend au client sous forme de 503. Les moteurs
locaux étaient pourtant **devant** l'API brain dans la liste : le processus mourait donc avant
d'atteindre le seul backend qui marche.

**Le routage se fait par santé, pas par ordre.** Un moteur qui s'est déclaré `degraded` ou
`offline` ne reçoit plus rien tant qu'un moteur sain sert la même méthode
([`fallback_adapter.py:115-173`](../../backend/adapters/inference/fallback_adapter.py)). Avant le
2026-08-10, le tri se contentait de mettre le moteur malade **en dernier** — donc lui donnait
100 % du trafic dès qu'il était seul. La refonte complète est décrite dans
[le plan de repli des adaptateurs](../../docs/plans/2026-08-10-adapters-inference-repli-plan.md).

**Une capacité absente n'est pas une panne.** Aucun moteur n'implémente les 35 méthodes du port.
Comptées **directement sur la classe, hors mixins** : `brain_api` 33, `google_genai` 20,
`unified_inference_adapter` 11, `local_text_adapter` 3. Les mixins
(`ClipVisionMixin`, `CcipVisionMixin`, `DepthEstimationMixin`…) en ajoutent, donc ces chiffres
sont un plancher, pas la couverture effective — la seule autorité reste le `CapabilityRegistry`,
qui la calcule à l'exécution.

Pour recompter après un refactoring — un `grep` sur `def` ne donne pas ce nombre, il rate les
`async def` et ramasse `__init__` et les fonctions imbriquées :

```bash
python -c "import ast,pathlib; t=ast.parse(pathlib.Path('backend/core/ports/inference_port.py').read_text(encoding='utf-8')); print(len({n.name for c in t.body if isinstance(c,ast.ClassDef) for n in c.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and not n.name.startswith('_')}))"
``` Un `CapabilityRegistry`
([`capability_registry.py`](../../backend/adapters/inference/capability_registry.py)) calcule une
fois pour toutes quel moteur sait faire quoi, et `InferenceNotImplementedError` fait passer au
suivant sans lever d'alerte de panne. Décision issue de
[la spec du registre de capacités](../../docs/specs/2026-06-23-fallback-capability-registry-design.md).

**Écarté :** sonder la santé de tous les moteurs dans le constructeur. C'était le comportement
d'origine ; il réveillait un GPU. Voir « Ce qui marche vraiment ».

## Où ça vit

- [`backend/adapters/inference/fallback_adapter.py`](../../backend/adapters/inference/fallback_adapter.py)
  — l'orchestrateur. C'est le fichier à lire en premier.
- [`backend/adapters/inference/unified_inference_adapter.py`](../../backend/adapters/inference/unified_inference_adapter.py)
  — le client Ollama / OpenAI-compatible (local, et aussi ce que le brain utilise en interne).
- [`backend/adapters/inference/brain_api_adapter.py`](../../backend/adapters/inference/brain_api_adapter.py)
  — le client HTTP du service GPU `animetix-brain`.
- [`backend/adapters/inference/brain_service.py`](../../backend/adapters/inference/brain_service.py)
  — le serveur FastAPI **qui tourne sur le GPU**, en face du précédent.
- [`backend/api/animetix/containers/inference.py`](../../backend/api/animetix/containers/inference.py)
  — le câblage : c'est ici que la chaîne est composée.
- [`backend/core/utils/local_models.py`](../../backend/core/utils/local_models.py)
  — la seule source de vérité des noms de modèles servis.
- [`deploy/Dockerfile.brain`](../../deploy/Dockerfile.brain)
  — ce que l'image GPU embarque réellement comme modèles.

Cartes : [[backend-adapters-inference]] (33 fichiers, 7 433 lignes),
[[backend-api-animetix-containers]], et [[cablage-di]] pour voir quel service reçoit quel moteur.

## Ce qui marche vraiment

### En local (développement)

`local_inference_enabled` rend `not is_production`
([`inference_config.py:69-72`](../../backend/core/utils/inference_config.py)), donc la chaîne
complète de six moteurs est active. Le premier est Ollama, sur
`http://localhost:11434/v1` par défaut
([`containers/inference.py:78`](../../backend/api/animetix/containers/inference.py)), avec le tag
`qwen2.5:7b-instruct` ([`local_models.py:26`](../../backend/core/utils/local_models.py)).

Conséquence à connaître : **si Ollama n'est pas installé, rien ne casse bruyamment.** Le moteur se
déclare `offline`, la chaîne descend, et les appels finissent chez Gemini ou chez le brain — donc
sur le réseau, et facturés. La configuration d'Ollama est explicitement traitée comme optionnelle
(`check_unified_config` ne signale qu'une URL malformée, jamais une URL absente,
[`inference_config.py:38-45`](../../backend/core/utils/inference_config.py)).

### En production

La chaîne est réduite à **deux** moteurs : `[brain_api, google_genai]`
([`containers/inference.py:59-60`](../../backend/api/animetix/containers/inference.py)). Tout ce
qui charge des poids dans le processus web est écarté par construction.

- `BRAIN_API_URL` est **obligatoire** : son absence lève une `ConfigurationError` au démarrage du
  conteneur ([`inference_config.py:29-35`](../../backend/core/utils/inference_config.py) et
  [`:75-88`](../../backend/core/utils/inference_config.py)). Il n'y a pas de mode dégradé sans
  brain.
- Le service brain tourne sur un **NVIDIA L4** avec `min_instances: 0`
  ([`deployments.yaml:22-27`](../../deploy/deployments.yaml)), en région `europe-west1`
  ([`deployments.yaml:11`](../../deploy/deployments.yaml)).
- L'étage de modération tourne sur un modèle **séparé et plus petit** — `qwen2.5:1.5b-instruct`
  ([`local_models.py:31`](../../backend/core/utils/local_models.py)) — épinglé sur un second
  `BrainAPIAdapter` ([`containers/inference.py:100-105`](../../backend/api/animetix/containers/inference.py)).
  Ce moteur n'est **pas** dans la chaîne de repli de production, mais il est bien **câblé pour la
  prod** : le conteneur `agentic` le branche directement sur le `GuardrailService`
  ([`agentic.py:264-271`](../../backend/api/animetix/containers/agentic.py)). Câblé n'est pas
  servi — le modèle qu'il demande n'est pas dans l'image déployée, voir ci-dessous. Voir aussi
  [la spec de l'étage SLM](../../docs/specs/2026-08-01-slm-moderation-tier-design.md).

**Aujourd'hui, la production ne sert rien du tout** : la facturation GCP est coupée depuis le
2026-08-03 11:57 UTC et tout renvoie 503
([RUNBOOK_BILLING_RESTORE.md](../../docs/RUNBOOK_BILLING_RESTORE.md)). Ce n'est pas un problème de
ce domaine, mais toute affirmation « en production » ci-dessus décrit la dernière révision
déployée, pas un service qui répond à l'instant où tu lis.

### Ce qui est câblé nulle part, ou câblé mais pas servi

**Le fine-tune « otaku » n'est dans AUCUNE image, et n'est pas servi.**
_(corrigé le 2026-08-26 — ce paragraphe renvoyait à `Dockerfile.brain:151` et `:205`, lignes qui
n'existent plus : le fichier fait 77 lignes depuis que le brain a perdu Ollama, et
`deploy/Dockerfile.llm` ne bake que `qwen3.8:27b` et `qwen2.5:1.5b-instruct`.)_
Le tag `otaku-qwen:7b` était déclaré en `ARG OLLAMA_MODEL` puis enregistré auprès d'Ollama par
`ollama create "$OLLAMA_MODEL"` dans l'ancien `Dockerfile.brain` ; aucune image ne le cuit plus.
`LLM_OLLAMA_MODEL` pointe sur le modèle **de base**. La raison est écrite en
commentaire dans [`local_models.py:13-25`](../../backend/core/utils/local_models.py) : servi à
l'identique, le fine-tune produit du texte corrompu (des chiffres injectés au milieu des mots,
des personnages inventés — « Izanagi Eikichi1 » comme héros de Chainsaw Man) là où le modèle de
base répond « Denji » proprement. Deux hypothèses ont été écartées avant ce verdict : dérive du
tokenizer et contamination du jeu de données. **Basculer dessus demande désormais un rebuild** :
poser `LLM_MODEL_NAME=otaku-qwen:7b` sur une image qui ne le cuit pas donne un 404 Ollama sur
chaque génération — précisément l'incident `qwen3.5:9b` décrit plus bas.

**L'étage de modération 1.5B est câblé, et le modèle qu'il demande n'est pas dans l'image
déployée.** C'est le même piège que l'incident `qwen3.5:9b` décrit plus bas, une deuxième fois, et
la chronologie le prouve :

- Le tag `qwen2.5:1.5b-instruct` est entré dans l'image par un seul commit :
  `git log -S "ARG GUARDRAIL_MODEL" -- deploy/Dockerfile.brain` n'en rend qu'un, `4d0936cf`
  (*feat(brain): bake a 1.5B moderator alongside the main model*), du **2026-08-01 19:03**.
- L'image servie en production a été construite depuis `1b0845bc`, du **2026-08-01 12:00**
  (voir [[infra-gcp-deploiement]]). `git merge-base --is-ancestor 4d0936cf 1b0845bc` sort en **1** :
  la cuisson du modérateur n'est **pas** un ancêtre du code déployé. L'inverse sort en 0 — elle est
  arrivée sept heures **après**.
- Et le job CI `deploy-brain-to-prod` ([`ci.yml:500-508`](../../.github/workflows/ci.yml)) n'a
  **jamais** abouti. Vérifié sur la **totalité** des 47 déclenchements manuels de `ci.yml`
  (`gh run list --workflow=ci.yml --event=workflow_dispatch --limit 100`, puis `gh run view <id>
  --json jobs` sur chacun) : 35 sont antérieurs à la création du job et ne le contiennent pas ;
  sur les 12 qui le contiennent, **10 `skipped`, 1 `failure` (2026-07-31), 1 `cancelled`**
  (2026-08-01, après 2 h 28). Zéro `success`.

Conclusion : sur la révision brain que la production a servie en dernier, un appel de modération à
`qwen2.5:1.5b-instruct` renvoie un **404 Ollama** — exactement comme `qwen3.5:9b` en son temps, et
avec la même invisibilité, puisque `/health` continue de répondre `online`. Le câblage DI est
correct ; c'est l'image qui est en retard.

**Non vérifié :** si l'image brain en production a été reconstruite à la main via
[`scripts/deploy/gcp/deploy_brain.py`](../../scripts/deploy/gcp/deploy_brain.py) après le
2026-08-01 — la facturation coupée empêche d'interroger la révision servie. C'est la seule porte
de sortie qui rendrait le modérateur fonctionnel. Voir [[ops/prod-revisions]].

**En production, quatre moteurs déclarés ne reçoivent jamais rien via la chaîne** :
`unified_inference_adapter`, `compact_reasoning_adapter`, `local_text_adapter` et
`local_guardrail_adapter` sont absents de la liste rendue par `build_inference_chain`
([`containers/inference.py:59-60`](../../backend/api/animetix/containers/inference.py)). Trois le
sont pour de bon ; le quatrième (`local_guardrail`) est rattrapé ailleurs, voir plus haut. Le
`diffusers_adapter`, lui, n'est dans aucune chaîne : il est appelé directement par la tâche
d'image auto-hébergée
([`tasks/__init__.py:137`](../../backend/api/animetix/tasks/__init__.py)).

### Le piège qui a coûté deux semaines de production

Un `health_check` prouve qu'un serveur **répond**, pas qu'il sait servir le modèle demandé.
Ollama renvoie 404 sur un tag inconnu, et ce 404 est invisible depuis la sonde. La production a
tourné ainsi : `deployments.yaml` épinglait `LLM_MODEL_NAME=qwen3.5:9b`, un tag qu'aucune image
brain n'enregistre — chaque génération échouait pendant que `/health` répondait `online`. Le
constat est écrit dans le manifeste lui-même
([`deployments.yaml:35-43`](../../deploy/deployments.yaml)) et dans le docstring de
`_downgrade_if_model_unserved`
([`unified_inference_adapter.py:646-660`](../../backend/adapters/inference/unified_inference_adapter.py)).

Deux garde-fous en sont sortis, et ils tiennent aujourd'hui :

1. `_downgrade_if_model_unserved` compare le tag demandé à la liste réellement servie par
   `/api/tags` et déclasse le moteur en `degraded` si le tag manque
   ([`unified_inference_adapter.py:646-693`](../../backend/adapters/inference/unified_inference_adapter.py)).
2. Un test compare les tags de `local_models.py` et de `deployments.yaml` à ce que
   `Dockerfile.brain` cuit vraiment
   ([`tests/deploy/test_brain_model_tag_is_baked.py`](../../tests/deploy/test_brain_model_tag_is_baked.py)).

`deployments.yaml` ne porte plus aucun `LLM_MODEL_NAME` : le tag servi a désormais une source
unique, la constante Python.

## Pièges

**Mocker le provider entier du conteneur cache les bugs de câblage.** Le motif est en place dans
[`tests/api/test_labs_coverage.py:175-177`](../../tests/api/test_labs_coverage.py) : tout provider
non explicitement remplacé reçoit un `provider.override(MagicMock())`. Un `MagicMock` répond à
n'importe quel nom de méthode et à n'importe quel kwarg — donc un service branché sur un moteur
qui n'a pas la méthode appelée passe le test et plante en vrai. Ne remplacer que
`inference.inference_engine`, et asserter l'identité de l'objet reçu, jamais `hasattr`.

**Le sondage de santé coûte de l'argent.** Toute construction de `FallbackInferenceAdapter`
sondait autrefois tous ses moteurs, dont le brain sur L4 : n'importe quel job planifié réveillait
donc un GPU sans faire la moindre inférence. Le sondage est devenu paresseux le 2026-08-11
(commit `2bcda453`, et le commentaire est resté dans
[`fallback_adapter.py:64-69`](../../backend/adapters/inference/fallback_adapter.py) pour empêcher
la régression). Détail chiffré dans [[infra-gcp-deploiement]].

**Le cache de santé a un TTL de 10 s** (`FALLBACK_HEALTH_TTL_SECONDS`,
[`fallback_adapter.py:55-59`](../../backend/adapters/inference/fallback_adapter.py)). Entre deux
sondes, un moteur qui se dit `online` mais échoue à chaque appel absorbe tout le trafic. Un échec
à l'appel invalide le cache pour raccourcir cette fenêtre — c'est voulu, pas un effet de bord.

**Un `[]` ou un `{}` rendu n'est pas toujours une réponse.** Pour dix-sept méthodes, un résultat
vide est une panne déguisée et la chaîne continue ; pour les autres, un vide est une réponse
légitime et la chaîne s'arrête. La table est dans
[`result_policy.py`](../../backend/adapters/inference/result_policy.py). Ajouter une méthode au
port sans l'y inscrire, c'est choisir le second comportement par défaut, en silence.

**La suite de tests n'a aucun garde-fou réseau global.** Le seul mécanisme est un `skip` gracieux
des tests marqués `integration` **quand Ollama est injoignable**
([`tests/conftest.py:25-59`](../../tests/conftest.py)). Sur une machine où Ollama tourne, ces
tests ne sont pas skippés : ils partent en vrai sur le modèle local. Une suite verte ne prouve
donc pas qu'un test est isolé — elle peut simplement signifier que le backend répondait.
**Non vérifié :** le nombre exact d'appels réseau que la suite complète émet ; aucun relevé n'est
versionné dans le dépôt.

**Le garde-fou par regex ne protège de rien tout seul.** `JAILBREAK_REGEX`
([`guardrail_service.py:25`](../../backend/core/domain/services/guardrail_service.py)) a été
mesuré au banc à **AUC 0,4998, c'est-à-dire le hasard** : 94,27 % des attaques manquées, et un
FPR de 0,00 % sur le trafic de catalogue ordinaire — d'où l'angle mort, il ne faisait jamais de
bruit ([design du pré-filtre CPU, §10.1](../../docs/plans/2026-08-07-guardchain-cpu-prefilter-design.md)).
Un classifieur CPU (`char_ngram_v1`, AUC 0,9944) a été câblé après lui ; c'est lui qui filtre, pas
la regex. Ne pas citer la regex comme une protection existante.

## Voir aussi

- [Plan : repli des adaptateurs d'inférence](../../docs/plans/2026-08-10-adapters-inference-repli-plan.md)
  — la refonte du routage par santé, 2026-08.
- [Spec : registre de capacités du fallback](../../docs/specs/2026-06-23-fallback-capability-registry-design.md)
- [Spec : validation des variables d'environnement d'inférence](../../docs/specs/2026-06-23-inference-env-vars-validation-design.md)
- [Spec : étage SLM de modération](../../docs/specs/2026-08-01-slm-moderation-tier-design.md)
- [Spec : streaming asynchrone](../../docs/specs/2026-06-23-async-stream-inference-design.md)

Les plans d'implémentation correspondants, tous de la vague de refonte de juin 2026 — utiles quand
on veut savoir *comment* un de ces designs a été mis en œuvre, pas seulement ce qu'il décidait :
[registre de capacités](../../docs/plans/2026-06-23-fallback-capability-registry.md) ·
[validation des variables d'environnement](../../docs/plans/2026-06-23-inference-env-vars-validation.md) ·
[streaming asynchrone](../../docs/plans/2026-06-23-async-stream-inference-plan.md) ·
[base LazyLocalModelAdapter](../../docs/plans/2026-06-23-lazy-local-model-adapter-base.md), qui
dédoublonne les adaptateurs.

Le passage de `UnifiedInferenceAdapter` des mixins à la composition, pilote de cette même vague :
[design](../../docs/specs/2026-06-23-unified-inference-composition-pilot-design.md) et
[plan](../../docs/plans/2026-06-23-unified-inference-composition-pilot.md).

L'assainissement du jeu de données du fine-tune otaku — le dossier qui explique pourquoi le modèle
affiné est cuit dans l'image sans être servi :
[design](../../docs/specs/2026-07-17-otaku-dataset-sanitation-design.md) et
[plan](../../docs/plans/2026-07-17-otaku-dataset-sanitation-plan.md).

- [EXPLICATION_IA.md](../../docs/EXPLICATION_IA.md) — la vision d'ensemble annoncée du cycle
  cognitif en six phases. À lire en sachant qu'elle décrit l'intention : elle nomme des modèles
  (DeepSeek-R1, Llama 3, Jina-v3, SDXL) qui ne sont pas ceux que
  [`local_models.py`](../../backend/core/utils/local_models.py) déclare.
- [[infra-gcp-deploiement]] — où tourne le brain, et ce qu'il coûte.
