# Le L4 en temps partagé : un bail VRAM pour les labos lourds — design

_2026-09-12. Cadrage validé en conversation, section par section. Suite de
[`2026-09-11-labs-local-e2e-design.md`](2026-09-11-labs-local-e2e-design.md)._

## But

Que **tout ce que les labos chargent tienne sur le L4** (24 Go de VRAM) de
l'image brain servie — sans deuxième GPU, sans réduire les modèles au point
de ne plus rien valoir.

Ce que la mesure du 2026-09-11 avait masqué (le poste substituait des modèles
de 8 Go) : les défauts de prod ne tiennent **pas** sur le L4. Le 27B
(`otaku-qwen3.8:27b`, Q4_K_M, ctx 4096) occupe **17,7 Go** résidents ; il reste
~7 Go. Le VLM par défaut (`Qwen3-VL-30B-A3B` bf16 ≈ 60 Go), le VLM vidéo
(`Qwen3-VL-8B` bf16 ≈ 17 Go) et la diffusion (`FLUX.1-schnell` fp16 + T5 ≈ 34 Go)
ne peuvent **jamais** se charger là. Les labos qui touchent un VLM ou la
diffusion sont donc morts en prod par construction — par le choix des modèles,
pas par le GPU.

Politique choisie : **temps partagé**. Un lab lourd demande à Ollama de
décharger le 27B, charge son modèle, exécute, garde le modèle jusqu'à ce
qu'un autre besoin l'évince ; le 27B revient au prochain appel texte (~2 min
depuis le disque du conteneur). Le prix est la latence des bascules ; il est
explicite.

## 1. Budget et modèles

| capacité | modèle | VRAM déclarée | note |
|---|---|---|---|
| texte (résident par défaut) | `otaku-qwen3.8:27b` Q4_K_M, ctx 4096 | 17 700 Mo | déchargé seulement quand un gros en a besoin |
| VLM image et vidéo | `Qwen/Qwen2.5-VL-7B-Instruct` bf16 | 16 000 Mo | une variable pour les deux usages — **amendé par la mesure L4 du 2026-09-17** : le VLM vidéo reste `Qwen3-VL-8B` (défaut du code, 16 864 Mo mesurés) et le VLM image reste SmolVLM + OwlV2 (4 586 Mo), voir `docs/analysis/2026-09-12-brain-l4-lease.md` |
| diffusion image (inpaint bulles, image→anime, génération) | `black-forest-labs/FLUX.1-schnell` en **nf4** (transformer + T5 4-bit, VAE/CLIP fp16) | 12 000 Mo | quantifié au chargement (`diffusers` + `bitsandbytes`) |
| diffusion vidéo (FateZero) | `stabilityai/sdxl-turbo` fp16 | 7 000 Mo + ~4 000 d'activations | seule famille à UNet : le `CrossFrameAttentionProcessor` s'y pose ; FLUX n'a pas d'UNet |
| XTTS / AudioLDM / Kyutai STT / TrOCR / depth / CLIP / ColPali / reranker | inchangés | 2 000 / 1 300 / 2 500 / 1 300 / 100 / 600 / 6 000 / 500 | cohabitent avec le 27B |

Règles :
- un seul **gros** (`vlm`, `flux`, `sdxl_turbo`) chargé à la fois ; les petits cohabitent avec n'importe quoi ;
- le 27B n'est évincé **que** par un gros ; après, il revient au prochain appel texte ;
- plafond de planification **22 000 Mo** (activations, fragmentation) ; la table des coûts vit à un seul endroit (`GPU_COSTS_MB` dans `core/utils/local_models.py`, indexée par **nom de modèle**), et un test vérifie qu'aucun « résident + un petit » ne dépasse 22 000 ;
- les coûts sont des ordres de grandeur documentés ; la mesure réelle vient du L4. Un modèle plus lourd que déclaré échoue au chargement → 503 nommant la capacité, et la table se corrige.

## 2. Le bail — `adapters/inference/gpu_budget.py`

`GpuBudget(capacity_mb, costs, llm: LlmResident, engine)` — un par processus (le brain est un seul uvicorn).
- `llm.unload()` = `POST /api/generate {"model", "keep_alive": 0}` ; `llm.is_loaded()` = `GET /api/ps` (pas un drapeau interne : Ollama décharge seul au `keep_alive`).
- `engine.release(capability)` ne libère que les attributs de cette capacité (`MODEL_ATTRS` devient `MODEL_ATTRS_BY_CAPABILITY`) ; `release_models()` reste (tout).

`with budget.lease(capability):`
1. verrou `threading.RLock` (réentrant : manga translate enchaîne OCR → LLM → FLUX dans un même appel) ; attente bornée (5 min) → `GpuBudgetError` ;
2. capacité déjà résidente → marquer récente, exécuter ;
3. sinon `besoin = cost`, `libre = mem_get_info()` ; tant que `libre < besoin` : évincer le plus ancien résident autre que la demande — mixin → `engine.release(cap)`, LLM → `llm.unload()` puis attendre (poll ≤ 30 s) ; plus rien à évincer et toujours court → `GpuBudgetError` ;
4. exécuter (le chargement paresseux réel est dans la capacité), enregistrer comme résident, rendre.

Le bail tient **pendant** l'inférence, pas seulement le chargement : un texte concurrent ne peut pas évincer un modèle en plein calcul. `/generate` prend `lease("llm")` : il attend le lourd, évince le gros si le 27B ne rentre pas, appelle Ollama qui recharge. Pas de parallélisme GPU.

Les petits passent par le bail (suivis, libérables) mais n'évincent jamais le LLM. Sans CUDA (tests, CPU), le bail est un **no-op**.

`GpuBudgetError` → dans le brain, `handle_brain_errors` la traduit en **503** `{"error": "gpu_budget", "message": "Le GPU ne peut pas servir <capacité> maintenant."}` ; dans le web local, la vue voit une `InferenceError` (503 des vues existantes).

## 3. Points d'intégration

Le bail se pose **dans le moteur** (`UnifiedInferenceAdapter` et ses mixins), pas dans les 30 handlers : le brain et le web local sont couverts d'un coup. Chaque méthode de capacité enveloppe chargement **et** exécution dans `with self.gpu_budget.lease(<clé>)`.

| clé | capacités du port | attributs |
|---|---|---|
| `llm` | `generate`, `generate_structured`, `stream_generate`, `get_diagnostics`, `calculate_uncertainty` | Ollama (`unload`) |
| `vlm` | `generate_image_description`, `describe_video`, `get_video_temporal_embeddings`, `localize_video_actions`, `detect_objects` | `_vlm_model`, `_vlm_processor`, `_video_vlm`, `_video_processor`, `_detector_pipeline` |
| `flux` | `generate_image`, `transform_image_to_anime`, `inpaint_text_bubbles` | `pipe`, `_img2img_pipe`, `_inpaint_pipe` |
| `sdxl_turbo` | `transform_video_to_anime` | `_video_pipe` (nouveau, séparé) |
| `xtts`, `audioldm`, `stt`, `ocr`, `depth`, `clip`, `colpali`, `rerank` | audio, OCR, profondeur, CLIP/ColPali, reranker | attributs actuels |

`UnifiedInferenceAdapter.__init__` construit son `GpuBudget` depuis `torch.cuda` (capacité réelle) et `GPU_COSTS_MB` (par nom de modèle : le poste et le L4 partagent le code, seuls les chiffres changent). Le fallback n'a rien à savoir.

Sur le poste : capacité 8 Go, `qwen2.5:7b-instruct` 5 000, `Qwen2-VL-2B` 4 500, `sd-turbo` 2 500 — mêmes règles, mêmes bascules : la sonde mesure **l'orchestration réelle**.

## 4. Déploiement (préparé, pas exécuté)

- `deploy/deployments.yaml`, service `brain` : `memory: "32Gi"`, `cpu: 8` — la quantification nf4 fait transiter les shards bf16 par la RAM.
- `deploy/Dockerfile.brain-otaku` : `LOCAL_VLM_MODEL_ID=Qwen/Qwen2.5-VL-7B-Instruct`, `LOCAL_VIDEO_VLM_MODEL_ID` idem, `LOCAL_DIFFUSION_MODEL=black-forest-labs/FLUX.1-schnell`, `LOCAL_VIDEO_DIFFUSION_MODEL=stabilityai/sdxl-turbo`, `DIFFUSION_QUANT=nf4`. Les défauts de `local_models.py` ne changent pas ; l'image choisit.
- Poids non bakés : chaque démarrage à froid retélécharge (~40 Go pour VLM + FLUX à quantifier) — limite honnête ; un volume GCS sur `HF_HOME` la supprimerait (TODO, hors lot).
- `bitsandbytes` dans `requirements-brain` si absent.
- Manuel, dit dans le README : construire, déployer, relancer la sonde contre le web de prod. Rien n'est réveillé par cette branche.

## 5. Preuve à blanc, tests, livrables

Tests (`tests/adapters/test_gpu_budget.py`, faux `mem_get_info`/Ollama/moteur, capacité 24 000, table de la §1) : petit avec 27B résident → aucune éviction ; gros avec 27B → `unload()` puis chargement ; `llm` avec `vlm` résident → `release("vlm")` ; deux gros de suite → LRU ; réentrance ; impossible → `GpuBudgetError` → 503 dans le brain ; sans CUDA → no-op ; garde de table (chaque capacité a une clé ; résident + petit ≤ 22 000).

Preuve d'orchestration sur le poste : sonde relancée avec le bail actif (`--no-release`, plus de `keep_alive:0` manuel) ; le journal du bail joint au rapport. Attendu : mêmes 20/22.

Livrables : cette spec ; le plan ; `gpu_budget.py` + intégration ; `_video_pipe` SDXL-Turbo ; nf4 FLUX ; env image + `deployments.yaml` ; sonde allégée ; rapport `docs/analysis/2026-09-12-labs-gpu-lease.md` ; README (brain : ce que le L4 charge et dans quel ordre) ; TODO (volume GCS, mesure L4).

Hors périmètre : déployer ; le volume GCS ; le service `llm` séparé ; toute mesure sur le L4.
