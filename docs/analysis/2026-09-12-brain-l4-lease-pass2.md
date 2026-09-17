# Brain sous bail VRAM sur le L4 — mesure du 2026-09-12 19:43

_Service : `https://animetix-brain-lease-eval-836616987676.europe-west1.run.app`. `OK` = 200 et le champ que le handler rend est non vide ; `UNAVAILABLE` = 503 (bail refusé ou moteur) ; `BROKEN` = autre. Latences : premier appel = téléchargement + chargement inclus._

## Environnement

- `service` : animetix-brain-lease-eval
- `region` : europe-west1
- `étapes` : 12
- `commit` : ab3b71fa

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
| 1 | generate-1 | `/generate` | llm | OK | 200 | 16.3 | text : 515 car./élts |
| 2 | depth | `/vision/depth` | depth | OK | 200 | 16.4 | depth_b64 : 57192 car./élts |
| 3 | describe-image | `/vision/describe` | vlm | OK | 200 | 195.0 | description : 4 car./élts |
| 4 | generate-2 | `/generate` | llm | OK | 200 | 27.3 | text : 536 car./élts |
| 5 | clone-voice | `/audio/clone-voice` | xtts | BROKEN | 500 | 31.1 | "Internal server error" |
| 6 | describe-video | `/video/describe` | video_vlm | OK | 200 | 277.5 | description : 226 car./élts |
| 7 | manga-translate | `/vision/manga/translate` | ocr+llm+flux | OK | 200 | 8.9 | image_url_or_b64 : 31051 car./élts |
| 8 | transform-image | `/vision/transform/anime` | flux | BROKEN | 500 | 0.7 | "Internal server error" |
| 9 | transform-video | `/video/transform/anime` | sdxl_turbo | OK | 200 | 700.2 | video_url_or_b64 : 53166 car./élts |
| 10 | soundscape | `/audio/generate/soundscape` | audioldm | OK | 200 | 316.4 | audio_url_or_b64 : 426766 car./élts |
| 11 | speech-to-speech | `/audio/speech-to-speech` | stt+llm+xtts | BROKEN | 500 | 279.6 | "Internal server error" |
| 12 | generate-3 | `/generate` | llm | OK | 200 | 17.2 | text : 494 car./élts |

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
| 19:36:25 | `event=load capability=depth free_mb=2678` |
| 19:36:42 | `event=unload_llm capability=llm free_mb=2250` |
| 19:36:42 | `event=wait capability=vlm free_mb=20606 waited_s=0.5 freed_mb=18356` |
| 19:36:42 | `event=load capability=vlm free_mb=20606` |
| 19:39:57 | `event=evict capability=depth free_mb=16376` |
| 19:39:59 | `event=wait capability=llm free_mb=16376 waited_s=2.0 freed_mb=468` |
| 19:40:00 | `event=evict capability=vlm free_mb=20962` |
| 19:40:00 | `event=wait capability=llm free_mb=20962 waited_s=0.0 freed_mb=4586` |
| 19:40:00 | `event=load capability=llm free_mb=20962` |
| 19:40:24 | `event=load capability=xtts free_mb=3941` |
| 19:40:55 | `event=unload_llm capability=llm free_mb=3941` |
| 19:40:55 | `event=wait capability=video_vlm free_mb=22297 waited_s=0.5 freed_mb=18356` |
| 19:40:55 | `event=load capability=video_vlm free_mb=22297` |
| 19:45:33 | `event=load capability=ocr free_mb=5605` |
| 19:45:33 | `event=evict capability=xtts free_mb=5605` |
| 19:45:33 | `event=evict capability=video_vlm free_mb=22297` |
| 19:45:33 | `event=wait capability=flux free_mb=22297 waited_s=0.0 freed_mb=16692` |
| 19:45:33 | `event=load capability=flux free_mb=22297` |
| 19:45:46 | `event=load capability=sdxl_turbo free_mb=22297` |
| 19:57:28 | `event=load capability=audioldm free_mb=22255` |
| 20:02:45 | `event=load capability=stt free_mb=21365` |
| 20:06:26 | `event=load capability=llm free_mb=19083` |
| 20:07:21 | `event=evict capability=ocr free_mb=1217` |
| 20:07:21 | `event=evict capability=flux free_mb=1217` |
| 20:07:21 | `event=evict capability=sdxl_turbo free_mb=1279` |
| 20:07:23 | `event=wait capability=xtts free_mb=1279 waited_s=2.0 freed_mb=62` |
| 20:07:23 | `event=evict capability=audioldm free_mb=2027` |
| 20:07:23 | `event=wait capability=xtts free_mb=2027 waited_s=0.0 freed_mb=748` |
| 20:07:23 | `event=load capability=xtts free_mb=2027` |
|  | `résidents à la fin : stt, xtts, llm` |
|  | `--- Cloud Logging (refus, WARNING) ---` |
| 18:47:00 | `gpu_budget: translate_manga_page refus? : flux (34000 Mo) ne tient pas sur ce GPU (22000 Mo planifiables)` |
| 18:47:05 | `gpu_budget: transform_image_anime refus? : flux (34000 Mo) ne tient pas sur ce GPU (22000 Mo planifiables)` |
