# Labos sous bail VRAM — seconde passe locale (2026-09-12)

_Suite de [`2026-09-11-labs-local-e2e.md`](2026-09-11-labs-local-e2e.md). Spec [`docs/specs/2026-09-12-gpu-lease-design.md`](../specs/2026-09-12-gpu-lease-design.md), plan [`docs/plans/2026-09-12-gpu-lease.md`](../plans/2026-09-12-gpu-lease.md). Commit mesuré : `90885d91` (branche `worktree-gpu-lease`, main fusionné). Poste : RTX 4060 Laptop 8 Go, substituts 8 Go. **Rien n'est déployé, le L4 n'a pas été réveillé.**_

## Ce que cette passe prouve, et ce qu'elle ne prouve pas

**Prouvé : l'orchestration.** La sonde n'a plus décharge Ollama à la main ni appelé `release-models/` entre deux labos (option `--release` désactivée) : c'est le bail du moteur qui a fait les bascules, et son journal les montre — 24 événements, dont **1 `unload_llm`, 6 `evict`, 9 `load`** et une seule ligne `wait` par éviction. **Verdict : 20 OK / 2 UNAVAILABLE / 0 BROKEN, le même 20/22 que la passe du 11/09**, cette fois sans aucune libération manuelle. Les deux `UNAVAILABLE` sont inchangés et honnêtes (YouTube 403 ; FateZero en OOM, 0 Bx débité).

**Ce que le journal montre, dans l'ordre** (VRAM libre en Mo au moment de l'événement) :

1. Groupe B : `load llm` (7 096 libres) — le 7B d'Ollama est compté comme résident dès le premier appel texte.
2. Groupe C, sans bascule tant que ça tient : `flux` (sd-turbo, 7 096), `ocr` (7 034), `xtts` (5 706), `stt` (3 844) s'empilent **à côté du LLM** — quatre « petits » chargés, zéro éviction.
3. Premier gros besoin, le VLM vidéo (`video_vlm`, 4 500 déclarés, 2 226 libres) : trois évictions LRU en **6 secondes** — `ocr` (rien ne revient : pipeline sur CPU), `flux` (idem), `stt` (+2 322) — puis `load video_vlm` à 4 548. Dans la première passe du matin (commit `ca9ac39b`, avant la tâche 10b) ces mêmes évictions coûtaient **30 s chacune** : le bail attendait le plafond entier une VRAM qu'un pipeline déchargé sur CPU ne rendra jamais. Il s'arrête désormais dès que `mem_free` n'a plus bougé depuis 2 s (`settle_s`), et journalise une ligne par éviction au lieu d'une par demi-seconde (le journal de 200 entrées ne perd plus ses premiers `load`).
4. `unload_llm` (16:52:24) : le VLM image (`vlm`, SmolVLM + OwlV2 = 5 700) ne tient pas ; le LLM est le plus ancien résident libre, il sort — puis `xtts`, puis `video_vlm` (+4 430), et `load vlm` à 7 028.
5. Fin de passe : `audioldm` et `depth` cohabitent avec `vlm` ; FateZero évince `vlm` et charge `sdxl_turbo` (sd-turbo ici) à 4 882 libres — puis **OOM dans le calcul**, pas dans le chargement (« Tried to allocate 10.00 GiB » : l'attention inter-images sur 8 images 512²). 503, capacité nommée, rien débité.

**Une nuance de règle, lue dans le code et non dans la spec.** La spec dit « le 27B n'est évincé *que* par un gros ». L'implémentation évince le plus ancien résident libre, LLM compris (`_evict_oldest`) ; c'est la **table** qui garantit la règle sur le L4 : `tests/core/test_gpu_costs.py` refuse tout couple « 27B + un petit » au-dessus de 22 000, donc un petit n'a jamais *besoin* de la place du 27B et seul un gros le fait sortir. Sur le poste (7B = 5 000, `vlm` = 5 700, 8 Go) cette garantie n'existe pas, et le journal le montre : `vlm` a fait sortir le LLM. C'est le comportement attendu à 8 Go, et une raison de plus de mesurer sur le L4 plutôt que d'extrapoler.

**Non prouvé, et à ne pas lire entre les lignes :**

- **Le retour du LLM après éviction** (`load llm` suivant `unload_llm`). Dans l'ordre de la sonde, aucun appel texte ne suit le déchargement (les labos du groupe C qui restent n'appellent que le VLM, AudioLDM, depth, la diffusion). Le chemin est testé à blanc (`test_gpu_budget.py`), pas mesuré ici.
- **Les 24 Go et les modèles du L4** (`Qwen2.5-VL-7B`, FLUX nf4, SDXL-Turbo) : jamais chargés. Les coûts de la table sont des ordres de grandeur ; la mesure L4 les corrigera.
- **FateZero sur le L4** : la table déclare `sdxl-turbo` 7 000 + ~4 000 d'activations ; la mesure dit **10 Gio d'activations** pour 8 images 512² avec sd-turbo. Sur le L4, 27B déchargé (le bail le fait, `sdxl_turbo` est un gros), 7 000 + 10 240 ≈ 17,3 Go < 22 000 : ça devrait tenir — **non mesuré**. La ligne d'activations de la table est sous-estimée et doit être corrigée à la première mesure.
- Deux latences de groupe A et B ne sont pas des effets du bail : `seiyuu` 54 s (2,8 s le 11/09) et `tot` 109 s (76 s le 11/09) — le premier découvre 33 profils vocaux au lieu de 0, le second est la variance du 7B.

## Table : coûts déclarés vs VRAM pic mesurée sur le poste

| capacité | modèle (poste) | déclaré (Mo) | VRAM pic du lab (Mo, colonne « VRAM pic ») | lecture |
|---|---|---|---|---|
| llm | `qwen2.5:7b-instruct` | 5 000 | 5 422 (tot) | cohérent, le pic inclut le contexte |
| flux (image) | `stabilityai/sd-turbo` | 2 500 | 5 492 → 5 668 (manga-clean, translate, LLM résident) | +250 sur le LLM : l'inpaint sd-turbo tient en ~700 |
| xtts | XTTS v2 | 2 000 | 7 530 (voice-cloning, avec LLM + sd-turbo + OCR) | cohérent (+1 800) |
| stt | Kyutai 1B | 2 500 | 7 914 (s2s) | plafond du GPU atteint, pas de marge à lire |
| video_vlm / vlm | `Qwen2-VL-2B` / SmolVLM+OwlV2 | 4 500 / 5 700 | 7 914 (soundscape) | plafond |
| depth | depth-anything-small | 100 | 5 689 (spatial-depth, vlm résident) | cohérent |
| sdxl_turbo (vidéo) | `stabilityai/sd-turbo` | 2 500 | 7 759 puis OOM à +10 Gio | activations, pas chargement |

Le « VRAM pic » de la sonde est celui du GPU entier au moment de la réponse, résidents compris : il borne, il ne mesure pas un modèle isolé. La mesure par modèle viendra du journal du bail sur le L4 (`free_mb` avant/après chaque `load`).

## Rapport brut de la sonde


**Ce que `OK` veut dire** : la chaine route -> service -> moteur -> reponse fonctionne ET la reponse porte le champ que la page lit. La qualite des modeles de substitution n est pas evaluee. `UNAVAILABLE` = 503 avec message lisible (honnete). `BROKEN` = 500, 4xx inattendu, ou 200 sans le champ.

## Environnement

- `gpu` : NVIDIA GeForce RTX 4060 Laptop GPU
- `LLM_MODEL_NAME` : qwen2.5:7b-instruct
- `LOCAL_VLM_MODEL_ID` : Qwen/Qwen2-VL-2B-Instruct
- `LOCAL_VIDEO_VLM_MODEL_ID` : Qwen/Qwen2-VL-2B-Instruct
- `LOCAL_DIFFUSION_MODEL` : stabilityai/sd-turbo
- `torch` : 2.5.1+cu121
- `transformers` : 4.57.6
- `diffusers` : 0.37.0
- `commit` : 90885d91

## Resultats

| lab | groupe | verdict | HTTP | latence (s) | dBx | VRAM pic (Mo) | detail |
|---|---|---|---|---|---|---|---|
| compiler | A | OK | 200 | 3.7 | -20 | 93 |  |
| quantum | A | OK | 200 | 0.9 | -20 | 93 |  |
| synaptic | A | OK | 200 | 1.0 | -20 | 93 |  |
| liquid-nn | A | OK | 200 | 0.9 | 0 | 93 |  |
| strategy | A | OK | 200 | 1.0 | 0 | 93 |  |
| seiyuu | A | OK | 200 | 54.3 | 0 | 93 |  |
| latent-space | A | OK | 200 | 1.0 | 0 | 93 |  |
| tot | B | OK | 200 | 109.4 | -30 | 5422 |  |
| cove | B | OK | 200 | 37.5 | -20 | 5426 |  |
| diagnostics | B | OK | 200 | 2.8 | -10 | 5426 |  |
| swarm | B | OK | 200 | 14.4 | -50 | 5430 |  |
| manga-clean | C | OK | 200 | 39.0 | -20 | 5492 |  |
| manga-translate | C | OK | 200 | 29.8 | -20 | 5668 |  |
| manga-voice | C | OK | 202 | 0.8 | 0 | 5668 |  |
| voice-cloning | C | OK | 200 | 75.1 | -100 | 7530 |  |
| s2s | C | OK | 200 | 43.6 | -10 | 7914 |  |
| voice-profile-ingest | C | UNAVAILABLE | 503 | 5.7 | 0 | 7914 | La source YouTube n'a pas pu être téléchargée ; réessayez plus tard ou avec une autre vidéo. |
| soundscape | C | OK | 200 | 86.7 | -50 | 7914 |  |
| spatial-depth | C | OK | 200 | 7.4 | -15 | 5689 |  |
| spatial-3d | C | OK | 200 | 7.8 | -150 | 5689 |  |
| cinematic | C | OK | 200 | 3.2 | -500 | 5689 |  |
| fatezero | C | UNAVAILABLE | 503 | 49.3 | 0 | 7759 | Le transfert de style n'a pas pu rendre la vidéo : le moteur d'inférence a échoué. |

## Journal du bail

| heure | événement | capacité | VRAM libre (Mo) |
|---|---|---|---|
| 16:45:22 | load | llm | 7096 |
| 16:48:09 | load | flux | 7096 |
| 16:48:55 | load | ocr | 7034 |
| 16:49:30 | load | xtts | 5706 |
| 16:50:47 | load | stt | 3844 |
| 16:51:44 | evict | ocr | 2226 |
| 16:51:46 | wait | video_vlm | 2226 |
| 16:51:47 | evict | flux | 2226 |
| 16:51:49 | wait | video_vlm | 2226 |
| 16:51:50 | evict | stt | 4548 |
| 16:51:50 | wait | video_vlm | 4548 |
| 16:51:50 | load | video_vlm | 4548 |
| 16:52:24 | unload_llm | llm | 0 |
| 16:52:27 | wait | vlm | 720 |
| 16:52:28 | evict | xtts | 2598 |
| 16:52:30 | wait | vlm | 2598 |
| 16:52:31 | evict | video_vlm | 7028 |
| 16:52:31 | wait | vlm | 7028 |
| 16:52:31 | load | vlm | 7028 |
| 16:52:54 | load | audioldm | 1944 |
| 16:53:04 | load | depth | 1766 |
| 16:53:37 | evict | vlm | 4882 |
| 16:53:37 | wait | sdxl_turbo | 4882 |
| 16:53:37 | load | sdxl_turbo | 4882 |

Résidents à la fin : audioldm, depth, sdxl_turbo
