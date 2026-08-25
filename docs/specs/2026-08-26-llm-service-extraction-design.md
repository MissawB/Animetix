# Extraction du LLM hors du brain — servir Qwen3.8 sur un service dédié

Date : 2026-08-26
Statut : design validé, prêt pour plan d'implémentation

## Problème

Servir `qwen3.8:27b` (18 GB de poids) est impossible sur la L4 du brain
telle qu'elle est chargée aujourd'hui. Les logs de prod d'`animetix-brain`
montrent une carte de **22.0 GiB** dont la disponibilité retombe à
**11.8 GiB** au pic : trois modèles Ollama résidents simultanément (dont un
à `--ctx-size 32768`) plus les tours CLIP et CCIP torch. Il n'y a pas 18 GB
à prendre sur cette carte sans la vider presque entièrement.

## Décision

Extraire toute la génération de texte du brain vers un nouveau service
Cloud Run `animetix-llm`, où Qwen3.8 est seul sur sa carte avec le
guardrail. Le brain est réduit à la vision.

Options écartées :

- **Vider la L4 actuelle** — laisse ~20.7 GiB sur 22.0 avec un seul modèle
  résident, et sacrifie CLIP/CCIP.
- **RTX PRO 6000 Blackwell (96 GB)** — résout la place, mais impose
  `europe-west4` (migration de région) et un plancher de 20 CPU / 80 GiB
  de RAM. Ordre de grandeur de coût injustifiable sur un service déjà à
  ~200 $/mois pour zéro utilisateur.
- **Le brain proxifie vers le LLM** — diff minimale, mais chaque génération
  réveille les deux GPU en cascade. Annule le bénéfice du découplage.

## Architecture cible

```text
chat    ──> animetix-llm  (L4, europe-west1)
            ├─ qwen3.8:27b            num_ctx 4096
            └─ qwen2.5:1.5b-instruct  (guardrail)
               ~20.0 GiB / 22.0

vision  ──> animetix-brain (L4, europe-west1)
            └─ CLIP + CCIP, routes /vision/* et /video/*
```

Le guardrail déménage avec Qwen3.8 pour que le chemin de chat complet
(modération puis génération) tienne sur **une seule carte**. Sans ça,
chaque message de chat réveillerait deux L4 et doublerait le poste GPU.

### Budget VRAM

```text
qwen3.8 poids (Q4 + tour vision)   16.8 GiB
qwen3.8 KV @ num_ctx 4096           1.0 GiB
guardrail 1.5B                     ~1.5 GiB
buffers de calcul                  ~0.7 GiB
                                  ─────────
                                  ~20.0 GiB / 22.0   (91%)
```

Le KV se calcule à partir de `config.json` de `Qwen/Qwen3.8-27B` :
64 couches, 4 têtes KV, `head_dim` 256, soit
`2 × 64 × 4 × 256 × 2 octets` = **256 KiB par token**. C'est lourd : à
`num_ctx 8192` le KV coûterait 2.0 GiB, à 32768 il ferait 8 GiB et
dépasserait la carte. `num_ctx` est donc **verrouillé à 4096 dans le
Modelfile** — c'est un garde fonctionnel, pas un réglage de confort.

Marge restante : ~2 GiB. Toute addition ultérieure sur cette carte impose
de refaire ce calcul.

## Composants

### 1. `deploy/Dockerfile.llm` (nouveau)

Reprend la structure du runtime de `Dockerfile.brain` **sans les étages de
bake GGUF** (1a/1b/1c) : ils n'existaient que pour le fine-tune otaku, qui
est abandonné. Économie de ~90 min de build.

Bake `qwen3.8:27b` et `qwen2.5:1.5b-instruct`, tous deux tirés du registre
Ollama. Bakés et non pullés : le service descend à zéro et un téléchargement
au démarrage dépasserait la deadline de requête.

Modelfile : `PARAMETER num_ctx 4096`, plus les `PARAMETER stop` et le
`TEMPLATE` ChatML. Un `FROM` nu laisse le modèle générer jusqu'au bout de sa
fenêtre et mourir sur le timeout client à zéro token rendu.

Entrypoint : warm-up des deux modèles avant qu'uvicorn accepte du trafic,
comme le brain le fait déjà.

**Ollama doit être dépinglé.** `0.5.13` est antérieur à l'architecture
`qwen3_5` et ne sait pas la charger. La prémisse historique du pin (driver
Cloud Run 535) est périmée : la plateforme sert désormais **580.x.x
(CUDA 13.0)**, confirmé en prod par
`msg="inference compute" library=cuda ... driver=13.0 name="NVIDIA L4" total="22.0 GiB"`.

### 2. `deploy/deployments.yaml`

Entrée `llm` : `europe-west1`, `gpu: 1`, `gpu_type: nvidia-l4`, `cpu: 8`,
`memory: 32Gi`, `min_instances: 0`, `max_instances: 3`, port 7861.

32 GiB plutôt que le plancher de 16 GiB : streamer 18 GB de poids vers la
VRAM avec 16 GiB de RAM système est inutilement serré, et la doc Cloud Run
recommande 8 CPU / 32 GiB pour une L4.

Comme pour le brain, **aucun `LLM_MODEL_NAME` dans le manifeste**. Le tag
servi garde une source de vérité unique côté code. C'est cette dérive
manifeste/image qui avait produit la panne `qwen3.5:9b` : Ollama 404 sur un
tag non baké pendant que `/health` répondait « online ».

### 3. `deploy/Dockerfile.brain` (réduction)

Sortent : les trois étages GGUF, `otaku-qwen:7b`, le control
`qwen2.5:7b-instruct`, le candidat `qwen2.5:3b-instruct`, le guardrail
`qwen2.5:1.5b-instruct`. L'image passe de ~12 GB à ~2 GB.

Ollama sort également de l'image du brain : plus aucun modèle texte n'y est
servi.

**`brain_engine` reste en place.** C'est un `UnifiedInferenceAdapter` dont
les routes vision dépendent par ses mixins : `ClipVisionMixin`,
`CcipVisionMixin`, `VideoAnalysisMixin`, et le `vlm_mixin` qui charge
**SmolVLM** via transformers pour `/vision/describe` et `/video/describe`.
Aucun de ces chemins ne passe par Ollama. Retirer l'engine casserait la
vision.

Ce qui est retiré du brain, précisément : la route `/generate`, ainsi que
`engine_for()`, `_served_models()` et le cache `_engines` qui n'existent que
pour l'aiguillage texte. `brain_engine` cesse d'avoir un `api_base` Ollama
utile, mais sa construction demeure.

À noter pour le budget VRAM du brain : SmolVLM est un **troisième** modèle
vision résident, en plus de CLIP et CCIP. C'est ce qui explique les ~8 GiB
occupés en permanence sur la carte du brain avant tout chargement de LLM.

### 4. Câblage des appelants

Le web appelle `animetix-llm` en direct via une nouvelle `LLM_API_URL` et un
secret `LLM_API_KEY` (monté en `secretKeyRef`, comme `BRAIN_API_KEY` l'est
déjà sur le brain — jamais en clair dans une image), déclarés dans
`backend/core/config.py` à côté de `BRAIN_API_URL`.

Côté conteneur DI, **deux** providers sont concernés, tous deux dans
`backend/api/animetix/containers/inference.py` : `brain_guardrail_adapter`
(~ligne 100) et `brain_api_adapter` (~ligne 114). Ce sont les deux seuls
appelants texte du conteneur, et ils basculent ensemble puisque le guardrail
déménage avec le LLM.

`backend/api/animetix/containers/core_services.py:34` **ne bouge pas** :
c'est le `PipelineSyncAdapter`, un consommateur de synchronisation, pas de
génération.

`BRAIN_API_URL` est consommé à 15 endroits. **Six génèrent du texte** et
casseraient en silence s'ils n'étaient pas repointés :

- `backend/pipeline/characters/extract_akinetix_attributes.py:27`
- `backend/pipeline/characters/refine_characters.py:25`
- `backend/pipeline/data_intelligence.py:25`
- `backend/pipeline/evaluation/eval_ragas.py:34`
- `backend/pipeline/evaluation/compare_models_wandb.py:34`
- `backend/pipeline/mlops/evaluation_metrics.py:73`

Ils font partie du périmètre. Les laisser produirait le motif déjà vu deux
fois sur ce dépôt : CI verte, fonctionnalité morte.

Les consommateurs de vision (`workflows_client.py`, `pipeline_sync_adapter.py`)
gardent `BRAIN_API_URL` inchangé.

### 5. `scripts/deploy/gcp/deploy_llm.py`

Déploiement manuel, sur le modèle de `deploy_brain.py`. La CI ne construit
que le web : une image LLM ne sera **jamais** redéployée par un push.

## Tests

- Portage de `tests/deploy/test_brain_image_serves_a_model.py` et
  `test_brain_model_tag_is_baked.py` sur la nouvelle image : le code doit
  nommer un tag que l'image registre effectivement. C'est ce test qui a
  rattrapé la panne `qwen3.5:9b`.
- Test de config déploiement sur le modèle de `test_deploy_brain.py`.
- Sonde de bout en bout : un vrai POST de génération contre le service
  déployé, pas un `/health` qui ne mesure que la joignabilité.
- Garde sur `num_ctx` : asserter que le Modelfile registre bien 4096, la
  valeur dont dépend le budget VRAM.
- Non-régression du brain réduit : les routes `/vision/*` et `/video/*`
  répondent toujours après retrait des modèles texte.

## Séquence de validation

1. Probe job GPU (~10 MB, 4 min) : valider qu'un Ollama récent démarre sur
   le driver 580 et charge `qwen3.8:27b`, avec relevé de la VRAM réelle et
   du débit. **Avant** de construire l'image de ~19 GB.
2. Construction et déploiement manuel d'`animetix-llm`.
3. Repointage des appelants.
4. Réduction de l'image brain, en dernier — tant que le nouveau service
   n'est pas vérifié, le brain reste la porte de secours.

## Risques acceptés

- **Cold start** : une image de ~19 GB allonge le premier appel. Le
  warm-up dans l'entrypoint le paie avant que le trafic n'arrive, mais le
  démarrage d'instance reste plus long qu'aujourd'hui.
- **Marge VRAM de ~2 GiB** : suffisante, mais aucune addition ultérieure
  sur cette carte sans refaire le budget.
- **Le dépinnage d'Ollama échoue en silence** s'il tourne mal — d'où le
  probe en étape 1, non négociable.

## Hors périmètre

- Le fine-tune otaku est abandonné, pas migré.
- Aucune migration de région ni changement de type de GPU.
- Qwen3.8 est multimodal ; remplacer CLIP/CCIP par sa tour vision n'est
  pas dans ce travail.
