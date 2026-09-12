# Labos — preuve locale de bout en bout

_Passe finale du 2026-09-12 à 01:34 (démarrage à froid : serveur relancé, Ollama déchargé), commit `490f99f2` de la branche `worktree-labs-local-e2e`, après quatre passes de mesure et dix correctifs de code (D1–D10) — spec [`docs/specs/2026-09-11-labs-local-e2e-design.md`](../specs/2026-09-11-labs-local-e2e-design.md), sonde [`scripts/probe/labs_e2e.py`](../../scripts/probe/labs_e2e.py)._

**Bilan : 22 routes de labos sondées, 20 `OK`, 2 `UNAVAILABLE` honnêtes, 0 `BROKEN`.** Groupe A (CPU / données) 7/7, groupe B (texte via Ollama) 4/4, groupe C (gros modèles HF en processus) 9/11.

**Ce que `OK` veut dire, et rien de plus** : la chaîne route → service → moteur → réponse fonctionne sur le poste, **et** la réponse porte le champ que la page lit (`audio_data`, `model_url`, `image`…). La qualité des résultats des modèles de substitution (VLM 2B, sd-turbo, XTTS sur une voix synthétique) n'est **pas** évaluée : c'est une preuve de plomberie, pas de rendu. `UNAVAILABLE` = 503 avec message lisible, sans débit : honnête. `BROKEN` = 500, 4xx inattendu, ou 200 sans le champ attendu.

## Ce qui n'est pas prouvé, dit d'avance

- **La production.** Rien n'a été déployé, le L4 n'a pas été réveillé. Le brain distant sert d'autres modèles (27B, VLM 30B, FLUX) sur un autre GPU : ce rapport dit ce que le **code** fait, pas ce que **l'image servie** fait.
- **`manga-voice`** : hors prod, `MangaVoiceLabView` rend par construction un résultat **simulé** (`[Local Dev Fallback] Traduction simulée.`, URL audio factice, 0 Bx) parce que la vraie chaîne est un workflow GCP asynchrone. Le `OK` (202 + `task_id`) est mécaniquement vrai ; la chaîne réelle n'est pas prouvable sur le poste.
- **Le handler brain `/vision/manga/translate`** : le moteur a désormais la méthode qu'il appelait (`translate_manga_page`, testée unitairement), mais aucun brain n'a tourné ici.
- **`generate()` de Kyutai sous `torch.compile`** : le poste tourne sans dynamo (pas de MSVC) ; sur l'image Linux du brain, inductor exige gcc — non vérifié.

## Les deux `UNAVAILABLE`, et pourquoi ce n'est pas un échec

| lab | cause mesurée | verdict |
|---|---|---|
| `voice-profile-ingest` | `yt_dlp` : **HTTP 403** de YouTube (téléchargement refusé). Source externe, hors de notre contrôle. Avant D5 c'était un **500** anonyme. | 503 + message, solde intact |
| `fatezero` | **CUDA out of memory** : sd-turbo img2img sur 8 images 512² avec attention inter-images demande 11,9 Go ; le poste en a 8. Avant D4 la vue rendait **200 avec `video_url: ""` et facturait**. | 503 + message, solde intact |

Politique choisie : réparer si un modèle local tient en 8 Go, sinon annoncer honnêtement. FateZero est le seul lab qui n'a pas de remplaçant crédible en 8 Go ; réduire la résolution ou le nombre d'images est une décision produit, pas un correctif.

## Dix défauts de CODE trouvés par la mesure (aucun n'était visible en lisant le README)

| # | où | ce qui se passait | commit |
|---|---|---|---|
| D1 | `ai_schemas.InferenceMetadata.usage: Dict[str, int]` | Ollama 0.33 renvoie `prompt_tokens_details: {...}` → validation Pydantic **après** la génération : 88 s perdus par appel texte, puis chute sur les moteurs suivants. Tree of Thoughts passait de **368 s** à 76 s une fois corrigé. | `f0f87f39` |
| D2 | `VideoAnalysisMixin` | lisait `self.use_4bit`, attribut du seul `LocalTextAdapter` → la description vidéo n'a **jamais** fonctionné sur le moteur unifié | `76ef64fb` |
| D3 | `AudioMixin` | un chargement XTTS/AudioLDM échoué était avalé puis surgissait en `AttributeError: _tts_model`, cause perdue | `2ba20bb5` |
| D4 | `transform_video_to_anime` + `VideoFateZeroLabView` | l'échec était avalé (`return ""`), la vue **facturait une vidéo vide** en 200 | `be2d77b3` |
| D5 | `VoiceProfileIngestView` | YouTube refusé → 500 anonyme | `8de50d96` |
| D6 | sonde | refusait le 202 d'un workflow asynchrone | `2b738c1f` |
| D7 | `depth_estimation`, `clip_vision`, `video_analysis`, `vlm_mixin` | chargements paresseux par `hasattr` : après `release_models()` l'attribut existe (`None`), rien ne recharge → `'NoneType' object is not callable` | `785d2627`, `e0a01b9a` |
| D8 | `SoundscapeService` | « décrivait la première image » en envoyant **10 Ko de MP4** à PIL — jamais pu marcher | `708b7ac2`, `7c0a15a7` |
| D9 | `transform_video_to_anime` | `imageio.get_reader(BytesIO)` sans backend : la capacité n'a jamais lu une vidéo passée en octets | `dd75d7ac`, `7c0a15a7` |
| D10 | `AudioMixin._transcribe` | `KyutaiSpeechToTextProcessor(samples, …)` : le 1er positionnel est `images`, l'audio était ignoré, entrées vides | `ecc5c246` |

Plus, avant la sonde : `release_models()` (VRAM libérée entre deux capacités, `389c6b0a`/`8e0ae33b`), l'endpoint admin `labs/admin/release-models/` (`3aa54eb9`), `translate_manga_page` sur le moteur (`6644de90`/`18fef277`), `labs/availability/` (`65e2bd0c`) et le hub/les pages qui le lisent (`4ab1b9c8`, `28593c6b`, `490f99f2`).

## Six pièges d'ENVIRONNEMENT (poste), aucun n'est dans le dépôt

1. `xformers 0.0.35` **non déclaré** dans le venv, incompatible torch 2.5.1 (`GroupName`) : cassait l'import de `diffusers` → désinstallé.
2. coqui XTTS demande d'accepter la licence CPML par `input()` → « EOF when reading a line » → `COQUI_TOS_AGREED=1`.
3. `pydub` exige `ffmpeg` **et** `ffprobe` ; `imageio-ffmpeg` n'a que ffmpeg → `static-ffmpeg` (pip, venv seulement).
4. `generate()` de Kyutai passe par `torch.compile` ; pas de MSVC → `TORCHDYNAMO_DISABLE=1`.
5. Ollama garde ~5 Go tant que le 7B est chargé : `keep_alive: 0` avant le groupe C, `release-models` entre deux labos lourds.
6. `data/artifacts/*.json` n'est **plus dans le dépôt** depuis `d468da72` (« GCS devient la seule source de vérité ») : le Latent Space dépend désormais de l'hydratation GCS ; 11 fichiers copiés à la main pour la mesure. Idem `VoiceProfile` (33 lignes recopiées de la base de dev) — Seiyuu Discovery lit cette table.

## Substitutions de modèles (8 Go) et ce qu'elles coûtent

`qwen2.5:7b-instruct` (texte), `Qwen2-VL-2B-Instruct` (VLM image et vidéo, à la place de 30B/8B), `stabilityai/sd-turbo` (à la place de FLUX.1-schnell) ; XTTS v2, AudioLDM-s, Kyutai STT 1B, TrOCR, depth-anything-small inchangés. ≈ 14 Go sur `D:\hf-cache`. Latences à froid ci-dessous **incluent le chargement** (soundscape 113 s = VLM 2B + AudioLDM ; s2s 76 s = STT + LLM + XTTS).

## Environnement

- `gpu` : NVIDIA GeForce RTX 4060 Laptop GPU
- `LLM_MODEL_NAME` : qwen2.5:7b-instruct
- `LOCAL_VLM_MODEL_ID` : Qwen/Qwen2-VL-2B-Instruct
- `LOCAL_VIDEO_VLM_MODEL_ID` : Qwen/Qwen2-VL-2B-Instruct
- `LOCAL_DIFFUSION_MODEL` : stabilityai/sd-turbo
- `torch` : 2.5.1+cu121
- `transformers` : 4.57.6
- `diffusers` : 0.37.0
- `commit` : 490f99f2

## Resultats

| lab | groupe | verdict | HTTP | latence (s) | dBx | VRAM pic (Mo) | detail |
|---|---|---|---|---|---|---|---|
| compiler | A | OK | 200 | 3.3 | -20 | - |  |
| quantum | A | OK | 200 | 0.8 | -20 | - |  |
| synaptic | A | OK | 200 | 0.8 | -20 | - |  |
| liquid-nn | A | OK | 200 | 0.9 | 0 | - |  |
| strategy | A | OK | 200 | 0.8 | 0 | - |  |
| seiyuu | A | OK | 200 | 2.8 | 0 | - |  |
| latent-space | A | OK | 200 | 0.8 | 0 | - |  |
| tot | B | OK | 200 | 76.4 | -30 | 5331 |  |
| cove | B | OK | 200 | 34.7 | -20 | 5333 |  |
| diagnostics | B | OK | 200 | 2.1 | -10 | 5333 |  |
| swarm | B | OK | 200 | 13.2 | -50 | 5337 |  |
| manga-clean | C | OK | 200 | 38.5 | -20 | 155 |  |
| manga-translate | C | OK | 200 | 21.5 | -20 | 1483 |  |
| manga-voice | C | OK | 202 | 0.8 | 0 | 145 |  |
| voice-cloning | C | OK | 200 | 59.3 | -100 | 2043 |  |
| s2s | C | OK | 200 | 75.5 | -10 | 7880 |  |
| voice-profile-ingest | C | UNAVAILABLE | 503 | 3.0 | 0 | 3384 | La source YouTube n'a pas pu être téléchargée ; réessayez plus tard ou avec une autre vidéo. |
| soundscape | C | OK | 200 | 113.2 | -50 | 7942 |  |
| spatial-depth | C | OK | 200 | 7.9 | -15 | 2664 |  |
| spatial-3d | C | OK | 200 | 3.5 | -150 | 2664 |  |
| cinematic | C | OK | 200 | 8.5 | -500 | 2572 |  |
| fatezero | C | UNAVAILABLE | 503 | 27.1 | 0 | 7670 | Le transfert de style n'a pas pu rendre la vidéo : le moteur d'inférence a échoué. |
