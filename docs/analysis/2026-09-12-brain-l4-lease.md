# Le bail VRAM sur un vrai L4 — trois passes (2026-09-12 → 2026-09-17)

_Service jetable `animetix-brain-lease-eval` (europe-west1, L4 24 Go, 8 vCPU / 32 Gio, min 0), image dérivée de `brain:otaku27b` + code de la branche (`deploy/Dockerfile.brain-lease-eval`), `HF_HOME` sur le montage GCS `/mnt/models`. Sonde [`scripts/probe/brain_lease_probe.py`](../../scripts/probe/brain_lease_probe.py) : 12 routes FastAPI du brain, dans l'ordre qui fait jouer le bail. Rapports bruts : [passe 1](2026-09-12-brain-l4-lease-pass1.md) (image `lease-eval`), [passe 2](2026-09-12-brain-l4-lease-pass2.md) (`lease-eval-3`), passe 3 ci-dessous (`lease-eval-4`, commit `40617274`). **Rien de tout ceci n'est sur `animetix-brain`.**_

## Verdict

| passe | image | OK | ce qui a changé entre deux passes |
|---|---|---|---|
| 1 (12/09 18:24 UTC) | `lease-eval` | 6 / 12 | — |
| 2 (12/09 19:35 UTC) | `lease-eval-3` | 9 / 12 | FateZero corrigé (récursion), `torchaudio` déclaré, ENV de diffusion redits, route `/gpu-budget` |
| 3 (17/09 08:28 UTC) | `lease-eval-4` | **11 / 12** | VLM vidéo par sa vraie classe, XTTS sans le dossier vide du bucket |
| 4 (17/09 13:35 UTC, routes FLUX seules) | `lease-eval-5` | **4 / 4 → 12 / 12 en cumulé** | licence FLUX acceptée, cache pré-rempli depuis le poste, `sentencepiece`, VRAM orpheline rendue, pipelines FLUX partagés — [rapport](2026-09-17-brain-l4-flux-nf4.md) |

_Mis à jour le 2026-09-17 : la passe 4 lève ce dernier rouge, voir [`2026-09-17-brain-l4-flux-nf4.md`](2026-09-17-brain-l4-flux-nf4.md) — FLUX nf4 ≈ 4 536 Mo au repos, 12 000 déclarés._ Le seul rouge restant à la passe 3, `/vision/transform/anime` (et donc l'inpaint FLUX du manga), n'était **pas un défaut de code** : `black-forest-labs/FLUX.1-schnell` est un dépôt *gated* sur le hub et le compte `MissawB` (celui du secret `HF_TOKEN`) n'en a pas accepté la licence — `GatedRepoError 403` vérifié depuis le poste avec le jeton de prod, et sans jeton. Accepter la licence sur la page du modèle suffit ; FLUX nf4 (12 000 Mo déclarés) reste donc **non mesuré**.

## Ce que le journal du bail dit du L4 (passe 3, `GET /gpu-budget`)

| capacité | modèle | déclaré (Mo) | mesuré (Mo) | comment |
|---|---|---|---|---|
| llm | `otaku-qwen3.8:27b` Q4_K_M | 17 700 | **18 356** | rendus par `unload_llm` ; **rechargé en 25-30 s** par Ollama depuis l'image (la spec supposait ~2 min) — `generate-2` 29,7 s, `generate-3` 18,9 s |
| vlm | SmolVLM + OwlV2 | 5 700 | **4 586** | rendus à l'éviction |
| video_vlm | `Qwen/Qwen3-VL-8B-Instruct` fp16 | 17 000 | **16 864** | rendus à l'éviction ; description réelle de 1 453 caractères |
| xtts | XTTS v2 (hub) | 2 000 | **1 874** | |
| stt | Kyutai 1B | 2 500 | **≈ 2 280** | `free_mb` avant/après `load` |
| audioldm | AudioLDM-s | 1 300 | **748** | |
| depth | depth-anything-small | 100 | **468** | table corrigée à 500 |
| ocr, flux, sdxl_turbo | TrOCR, (FLUX non chargé), SDXL-Turbo | 1 300 / 12 000 / 7 000 | **≈ 0 au repos** | pipelines diffusers en `enable_model_cpu_offload` : ils ne tiennent la VRAM que pendant le calcul, l'éviction ne rend que 62 Mo |

**Ce qui est prouvé.** La règle fonctionne sur les 24 Go : quatre petits s'empilent à côté du 27B sans éviction ; `vlm` (SmolVLM) et le VLM vidéo font sortir le 27B (`unload_llm` à 08:29:18 et 08:34:50), et **le 27B revient au premier appel texte suivant, deux fois de suite, en moins de 30 s** — c'était le point non prouvé de la passe locale. Aucun `wait` n'a dépassé 2 s. FateZero rend une vidéo de 8 images (480 s, 700 s à la passe 2 avec le téléchargement de SDXL-Turbo) : le « 10 Gio d'activations » des passes précédentes était une récursion infinie du processeur d'attention, pas un coût.

**Ce que ça coûte, et qu'il faut dire.** Sur Cloud Run, le système de fichiers est en mémoire : les poids vivent sur le bucket `animetix-models` par gcsfuse, et **chaque premier chargement d'une capacité sur une instance coûte des minutes**, même en cache : SmolVLM (~4,5 Go) 195-219 s, Qwen3-VL-8B (16 Go) 277-323 s, XTTS 83 s, AudioLDM ~380 s (génération comprise), STT + 27B + XTTS (S2S) 301 s. Une fois en processus, les appels suivants sont rapides (`generate` 18 s, `depth` 18 s). Un disque local (volume persistant ou poids cuits dans l'image) est le levier suivant, pas un réglage du bail.

## Quatre défauts de prod trouvés par la mesure, tous antérieurs à la branche

1. **FateZero récursait sur lui-même** (`CrossFrameAttentionProcessor` appelait `attn.processor`, c'est-à-dire lui-même après `set_attn_processor`) : OOM sur toute carte, 8 comme 24 Go — corrigé (`13b57edd`).
2. **`torchaudio` absent du lock du brain** (extra de `coqui-tts`) : XTTS et le S2S en 500 — déclaré (`13b57edd`).
3. **Le VLM vidéo chargeait un Qwen3-VL avec la classe Qwen2-VL** (« size mismatch ») et rendait l'échec en 200 comme description — corrigé (`40617274`).
4. **XTTS prenait `/mnt/models/xtts_v2` pour un modèle** alors que le bucket n'y a qu'un `dummy.txt` — corrigé (`40617274`).

Plus deux faits d'infrastructure : l'image servie `brain:otaku27b` **ne porte pas** les `ENV` de `Dockerfile.brain-otaku` (construite avant) — sans eux le code prend FLUX fp16 à 34 000 Mo, que le bail refuse en 503 (bon verdict) ; et les `INFO` du bail **n'atteignent pas Cloud Logging** (seuls ses `WARNING` y arrivent), d'où la route `GET /gpu-budget` (`ab3b71fa`).

## Rapport brut de la passe 3

## Environnement

- `service` : animetix-brain-lease-eval
- `region` : europe-west1
- `étapes` : 12
- `commit` : 6a590c99

## /health avant : 200

```json
{
 "status": "online",
 "engine": "Ollama/Unified",
 "models": [
  {
   "name": "otaku-qwen3.8:27b",
   "model": "otaku-qwen3.8:27b",
   "modified_at": "2026-09-10T11:20:57Z",
   "size": 18060674776,
   "digest": "fe08e867a436e16706c507103a9da75a6446574ba10952f792ff48b703889e88",
   "details": {
    "parent_model": "qwen3.8:27b",
    "format": "gguf",
    "family": "qwen35",
    "families": [
     "qwen35"
    ],
    "parameter_size": "27.3B",
    "quantization_level": "Q4_K_M",
    "context_length": 262144,
    "embedding_length": 5120
   },
   "capabilities": [
    "completion",
    "tools",
    "thinking",
    "vision"
   ]
  },
  {
   "name": "qwen3.8:27b",
   "model": "qwen3.8:27b",
   "modified_at": "2026-09-10T11:20:50Z",
   "size": 17741872408,
   "digest": "887fd8a2da7984e9defdf605011b80831b90322e309922c74c74cda609b81fe4",
   "details": {
    "parent_model": "qwen3.8:27b",
    "format": "gguf",
    "family": "qwen35",
    "families": [
     "qwen35"
    ],
    "parameter_size": "27.3B",
    "quantization_level": "Q4_K_M",
    "context_length": 262144,
    "embedding_length": 5120
   },
   "capabilities": [
    "completion",
    "tools",
    "thinking",
    "vision"
   ]
  },
  {
   "name": "qwen2.5:3b-instruct",
   "model": "qwen2.5:3b-instruct",
   "modified_at": "2026-08-24T13:45:50Z",
   "size": 1929912432,
   "digest": "357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b",
   "details": {
    "parent_model": "",
    "format": "gguf",
    "family": "q
```

## Résultats

| # | étape | route | bail | verdict | HTTP | latence (s) | détail |
|---|---|---|---|---|---|---|---|
| 1 | generate-1 | `/generate` | llm | OK | 200 | 18.1 | text : 518 car./élts |
| 2 | depth | `/vision/depth` | depth | OK | 200 | 18.1 | depth_b64 : 57192 car./élts |
| 3 | describe-image | `/vision/describe` | vlm | OK | 200 | 219.2 | description : 4 car./élts |
| 4 | generate-2 | `/generate` | llm | OK | 200 | 29.7 | text : 608 car./élts |
| 5 | clone-voice | `/audio/clone-voice` | xtts | OK | 200 | 82.9 | audio_b64 : 210364 car./élts |
| 6 | describe-video | `/video/describe` | video_vlm | OK | 200 | 322.9 | description : 1453 car./élts |
| 7 | manga-translate | `/vision/manga/translate` | ocr+llm+flux | OK | 200 | 11.0 | image_url_or_b64 : 31051 car./élts |
| 8 | transform-image | `/vision/transform/anime` | flux | BROKEN | 500 | 0.9 | "Internal server error" |
| 9 | transform-video | `/video/transform/anime` | sdxl_turbo | OK | 200 | 480.2 | video_url_or_b64 : 53310 car./élts |
| 10 | soundscape | `/audio/generate/soundscape` | audioldm | OK | 200 | 381.5 | audio_url_or_b64 : 426766 car./élts |
| 11 | speech-to-speech | `/audio/speech-to-speech` | stt+llm+xtts | OK | 200 | 301.2 | audio_b64 : 231528 car./élts |
| 12 | generate-3 | `/generate` | llm | OK | 200 | 18.9 | text : 527 car./élts |

## /health après : 200

```json
{
 "status": "online",
 "engine": "Ollama/Unified",
 "models": [
  {
   "name": "otaku-qwen3.8:27b",
   "model": "otaku-qwen3.8:27b",
   "modified_at": "2026-09-10T11:20:57Z",
   "size": 18060674776,
   "digest": "fe08e867a436e16706c507103a9da75a6446574ba10952f792ff48b703889e88",
   "details": {
    "parent_model": "qwen3.8:27b",
    "format": "gguf",
    "family": "qwen35",
    "families": [
     "qwen35"
    ],
    "parameter_size": "27.3B",
    "quantization_level": "Q4_K_M",
    "context_length": 262144,
    "embedding_length": 5120
   },
   "capabilities": [
    "completion",
    "tools",
    "thinking",
    "vision"
   ]
  },
  {
   "name": "qwen3.8:27b",
   "model": "qwen3.8:27b",
   "modified_at": "2026-09-10T11:20:50Z",
   "size": 17741872408,
   "digest": "887fd8a2da7984e9defdf605011b80831b90322e309922c74c74cda609b81fe4",
   "details": {
    "parent_model": "qwen3.8:27b",
    "format": "gguf",
    "family": "qwen35",
    "families": [
     "qwen35"
    ],
    "parameter_size": "27.3B",
    "quantization_level": "Q4_K_M",
    "context_length": 262144,
    "embedding_length": 5120
   },
   "capabilities": [
    "completion",
    "tools",
    "thinking",
    "vision"
   ]
  },
  {
   "name": "qwen2.5:3b-instruct",
   "model": "qwen2.5:3b-instruct",
   "modified_at": "2026-08-24T13:45:50Z",
   "size": 1929912432,
   "digest": "357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b",
   "details": {
    "parent_model": "",
    "format": "gguf",
    "family": "q
```

## Journal du bail (Cloud Logging)

| heure (UTC) | ligne |
|---|---|
| 08:29:00 | `event=load capability=depth free_mb=2678` |
| 08:29:18 | `event=unload_llm capability=llm free_mb=2250` |
| 08:29:18 | `event=wait capability=vlm free_mb=20606 waited_s=0.5 freed_mb=18356` |
| 08:29:18 | `event=load capability=vlm free_mb=20606` |
| 08:32:57 | `event=evict capability=depth free_mb=16376` |
| 08:32:59 | `event=wait capability=llm free_mb=16376 waited_s=2.0 freed_mb=468` |
| 08:33:00 | `event=evict capability=vlm free_mb=20962` |
| 08:33:00 | `event=wait capability=llm free_mb=20962 waited_s=0.0 freed_mb=4586` |
| 08:33:00 | `event=load capability=llm free_mb=20962` |
| 08:33:27 | `event=load capability=xtts free_mb=3941` |
| 08:34:50 | `event=unload_llm capability=llm free_mb=1997` |
| 08:34:50 | `event=wait capability=video_vlm free_mb=20353 waited_s=0.5 freed_mb=18356` |
| 08:34:50 | `event=load capability=video_vlm free_mb=20353` |
| 08:40:12 | `event=load capability=ocr free_mb=3541` |
| 08:40:13 | `event=evict capability=xtts free_mb=5415` |
| 08:40:15 | `event=wait capability=flux free_mb=5415 waited_s=2.0 freed_mb=1874` |
| 08:40:15 | `event=evict capability=video_vlm free_mb=22279` |
| 08:40:15 | `event=wait capability=flux free_mb=22279 waited_s=0.0 freed_mb=16864` |
| 08:40:15 | `event=load capability=flux free_mb=22279` |
| 08:40:29 | `event=load capability=sdxl_turbo free_mb=22279` |
| 08:48:33 | `event=load capability=audioldm free_mb=22245` |
| 08:54:55 | `event=load capability=stt free_mb=21355` |
| 08:58:58 | `event=load capability=llm free_mb=19073` |
| 08:59:33 | `event=evict capability=ocr free_mb=1207` |
| 08:59:33 | `event=evict capability=flux free_mb=1207` |
| 08:59:33 | `event=evict capability=sdxl_turbo free_mb=1269` |
| 08:59:35 | `event=wait capability=xtts free_mb=1269 waited_s=2.0 freed_mb=62` |
| 08:59:36 | `event=evict capability=audioldm free_mb=2017` |
| 08:59:36 | `event=wait capability=xtts free_mb=2017 waited_s=0.0 freed_mb=748` |
| 08:59:36 | `event=load capability=xtts free_mb=2017` |
|  | `résidents à la fin : stt, xtts, llm` |
|  | `--- Cloud Logging (refus, WARNING) ---` |
