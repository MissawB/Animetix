# Brain sous bail VRAM sur le L4 — mesure du 2026-09-12 18:40

_Service : `https://animetix-brain-lease-eval-836616987676.europe-west1.run.app`. `OK` = 200 et le champ que le handler rend est non vide ; `UNAVAILABLE` = 503 (bail refusé ou moteur) ; `BROKEN` = autre. Latences : premier appel = téléchargement + chargement inclus._

## Environnement

- `service` : animetix-brain-lease-eval
- `region` : europe-west1
- `étapes` : 12
- `commit` : 37518c0d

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
| 1 | generate-1 | `/generate` | llm | OK | 200 | 18.7 | text : 483 car./élts |
| 2 | depth | `/vision/depth` | depth | OK | 200 | 22.4 | depth_b64 : 57192 car./élts |
| 3 | describe-image | `/vision/describe` | vlm | OK | 200 | 368.5 | description : 4 car./élts |
| 4 | generate-2 | `/generate` | llm | OK | 200 | 27.9 | text : 560 car./élts |
| 5 | clone-voice | `/audio/clone-voice` | xtts | BROKEN | 500 | 2.4 | "Internal server error" |
| 6 | describe-video | `/video/describe` | video_vlm | OK | 200 | 879.0 | description : 226 car./élts |
| 7 | manga-translate | `/vision/manga/translate` | ocr+llm+flux | UNAVAILABLE | 503 | 0.9 | {"error": "gpu_budget", "message": "flux (34000 Mo) ne tient pas sur ce GPU (22000 Mo planifiables)"} |
| 8 | transform-image | `/vision/transform/anime` | flux | UNAVAILABLE | 503 | 0.6 | {"error": "gpu_budget", "message": "flux (34000 Mo) ne tient pas sur ce GPU (22000 Mo planifiables)"} |
| 9 | transform-video | `/video/transform/anime` | sdxl_turbo | BROKEN | 500 | 271.1 | "Internal server error" |
| 10 | soundscape | `/audio/generate/soundscape` | audioldm | OK | 200 | 375.6 | audio_url_or_b64 : 426766 car./élts |
| 11 | speech-to-speech | `/audio/speech-to-speech` | stt+llm+xtts | BROKEN | 500 | 374.0 | "Internal server error" |
| 12 | generate-3 | `/generate` | llm | OK | 200 | 28.6 | text : 550 car./élts |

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
| 18:47:00 | `gpu_budget: translate_manga_page refus? : flux (34000 Mo) ne tient pas sur ce GPU (22000 Mo planifiables)` |
| 18:47:05 | `gpu_budget: transform_image_anime refus? : flux (34000 Mo) ne tient pas sur ce GPU (22000 Mo planifiables)` |
