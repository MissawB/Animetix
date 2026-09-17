# FLUX nf4 sur le L4 — la ligne manquante de la table (2026-09-17)

_Suite de [`2026-09-12-brain-l4-lease.md`](2026-09-12-brain-l4-lease.md). Même service jetable, image `brain:lease-eval-5` (commit `94ff6922`), sonde limitée aux routes FLUX et au rappel du 27B. **Rien de tout ceci n'est sur `animetix-brain`.**_

## Verdict : 4 / 4

| étape | route | latence | ce qu'elle prouve |
|---|---|---|---|
| generate-1 | `/generate` | 16,6 s | 27B résident |
| manga-translate | `/vision/manga/translate` | 685 s | OCR → 27B → **FLUX nf4 inpaint** : premier chargement (34 Go relus par gcsfuse, ~11 min, quantification comprise), image retouchée rendue (60 879 caractères contre 31 051 pour l'original) |
| transform-image | `/vision/transform/anime` | **32 s** | le pipeline img2img est construit par `from_pipe` sur l'inpaint déjà chargé : ni relecture ni seconde copie nf4 (à la passe précédente : 630 s puis 500) |
| generate-3 | `/generate` | 54,9 s | le 27B revient après FLUX (éviction de `ocr` et `flux`, +4 536 Mo, rechargement Ollama) |

## Ce qu'il a fallu pour y arriver, et qui n'est pas du réglage

1. **La licence** : `black-forest-labs/FLUX.1-schnell` est *gated* ; acceptée avec le compte `MissawB` le 2026-09-17 (403 avant, 200 après, vérifié avec le jeton de prod).
2. **gcsfuse n'écrit pas des shards de 9 Go** : le téléchargement depuis le conteneur échoue (« FlushFile: input/output error … chunk upload failed after 8 attempts ») et laisse 34 Go de `.incomplete` sur le bucket. Le cache a été **pré-rempli depuis le poste** : téléchargement local (33,7 Go, 48 min à ~11 Mo/s) puis envoi fichier par fichier au format `snapshots/<sha>/…` que gcsfuse sait lire (57 min) — script `scripts/deploy/gcp/push_hf_model_to_bucket.py`.
3. **`sentencepiece`** manquait au lock du brain : le tokenizer T5 tombait à la conversion depuis la version lente — **après** avoir posé ~20 Go de modules nf4 en VRAM.
4. **Un chargement raté laissait le GPU inutilisable** : `flux` restait résident avec 0 Mo à rendre, la VRAM orpheline n'appartenait à personne et le 27B ne revenait plus (« 17 700 demandés, 1 862 libres, plus rien à évincer ») jusqu'au redémarrage. Le bail retire la capacité, passe gc + cache CUDA, et retente ce ramassage avant de refuser (`94ff6922`).
5. **Trois pipelines, trois chargements** : txt2img, img2img et inpaint relisaient chacun 34 Go et doublaient la VRAM. `from_pipe` partage les composants ; c'est ce qui fait passer la route image de 630 s à 32 s.

## Coût mesuré

| capacité | déclaré | mesuré | lecture |
|---|---|---|---|
| flux (FLUX.1-schnell nf4, transformer + T5 en 4 bits) | 12 000 | **≈ 4 536 Mo au repos** (rendus à l'éviction, OCR compris ≈ 4 606) | l'offload CPU ne garde que les modules quantifiés sur le GPU ; le 12 000 déclaré couvre le calcul (activations bf16) et reste la bonne réservation |

Le premier chargement coûte ~11 min de lecture gcsfuse à chaque instance neuve ; le disque local ou les poids cuits dans l'image restent le levier suivant.

## Rapport brut

## Environnement

- `service` : animetix-brain-lease-eval
- `region` : europe-west1
- `étapes` : 4
- `commit` : 6655fa1c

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
| 1 | generate-1 | `/generate` | llm | OK | 200 | 16.6 | text : 555 car./élts |
| 2 | manga-translate | `/vision/manga/translate` | ocr+llm+flux | OK | 200 | 685.0 | image_url_or_b64 : 60879 car./élts |
| 3 | transform-image | `/vision/transform/anime` | flux | OK | 200 | 32.3 | image_url_or_b64 : 53471 car./élts |
| 4 | generate-3 | `/generate` | llm | OK | 200 | 54.9 | text : 456 car./élts |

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
| 13:35:20 | `event=load capability=ocr free_mb=2678` |
| 13:35:20 | `event=unload_llm capability=llm free_mb=2678` |
| 13:35:21 | `event=wait capability=flux free_mb=21034 waited_s=0.5 freed_mb=18356` |
| 13:35:21 | `event=load capability=flux free_mb=21034` |
| 13:47:20 | `event=evict capability=ocr free_mb=16428` |
| 13:47:21 | `event=evict capability=flux free_mb=20964` |
| 13:47:21 | `event=wait capability=llm free_mb=20964 waited_s=0.0 freed_mb=4536` |
| 13:47:21 | `event=load capability=llm free_mb=20964` |
|  | `résidents à la fin : llm` |
|  | `--- Cloud Logging (refus, WARNING) ---` |
