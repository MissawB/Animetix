# Labos : preuve locale de bout en bout — design

_2026-09-11. Cadrage validé en conversation, section par section._

## But

Rendre chaque labo « fonctionnel » **réellement utilisable**, où « utilisable » a été
défini ainsi :

- **Cible** : le poste de développement (RTX 4060 Laptop, 8 Go de VRAM, Ollama
  local). Rien n'est déployé, le L4 n'est pas réveillé.
- **Preuve** : une sonde scriptée et rejouable qui frappe chaque route de labo
  avec un vrai payload, et un rapport daté écrit depuis la mesure.
- **Échecs** : un lab est réparé si un modèle local crédible tient en 8 Go ou si
  le défaut est du câblage ; sinon il annonce honnêtement son indisponibilité.
  **Rien n'est retiré.**

Ce que « OK » signifie dans le rapport : la chaîne route → service → moteur →
réponse fonctionne **et** la réponse porte le champ que la page lit. Pas la
qualité du résultat des modèles de substitution.

## Ce qui borne le sujet (mesuré)

- Un seul GPU de 8 Go. Ollama garde ~5 Go tant qu'un 7B est chargé ; XTTS,
  AudioLDM, Stable Diffusion, STT ont besoin de cette place. Séquence, pas
  parallélisme.
- En local, `UnifiedInferenceAdapter` porte les mixins **en processus** dans
  Django ; il n'y a pas de brain distant. Chaîne : Unified (Ollama) →
  CompactReasoning → LocalText → BrainAPI → Gemini.
- Les modèles par défaut de `core/utils/local_models.py` ne tiennent pas
  (`Qwen3-VL-30B-A3B` ≈ 60 Go, `FLUX.1-schnell` ≈ 24 Go) : substitution par
  variables d'env, sans code.
- `translate_manga_page` n'existe pas sur le moteur ; mais le flux web
  (`MangaFlowService`) compose déjà OCR → LLM → inpaint à partir de capacités
  que le moteur local implémente. Le trou n'affecte que le serveur brain.

## Inventaire des labos par dépendance

| groupe | labos | dépendance |
|---|---|---|
| A | Quantum, Synaptic, Liquid NN, Strategy (CFR), Compiler (Numba), Seiyuu, Latent Space | CPU / données commitées |
| B | Tree of Thoughts, CoVe, Neural Diagnostics, Swarm, `stream/tot/` | texte via Ollama |
| C | Manga Lab (clean, translate), Manga Voice, Voice Lab / clonage, S2S, Soundscape, ingestion de profil vocal, Spatial (depth, generate-3d, cinematic), Video FateZero | gros modèles HF en processus |
| D | Video RAG, Visual Nexus, Multiverse, Diorama | **données absentes — hors périmètre** |

## 1. Pile locale

Existante, documentée en mémoire, rien à construire :

- Django : `.venv\Scripts\python.exe manage.py runserver 8000 --noreload` depuis
  `backend/api`.
- Ollama lancé à la main : `OLLAMA_CONTEXT_LENGTH=8192`, `OLLAMA_MODELS=D:\.ollama\models`,
  `LLM_MODEL_NAME=qwen2.5:7b-instruct` (seul modèle mesuré 100 % GPU ici).
- Séquence imposée par la sonde : A, puis B, puis `keep_alive: 0` à Ollama,
  puis C un lab à la fois avec libération des modèles entre deux.

Seul ajout à la pile : `release_models()` (section 4).

## 2. La sonde — `scripts/probe/labs_e2e.py`

**Ce qu'elle frappe.** Le vrai serveur HTTP local, avec la même auth et la même
facturation que le navigateur : session via `auth/login/`, utilisateur `probe`
créé/rechargé à 100 000 Bx par ORM, solde lu via `billing/wallet/mine/` avant
et après chaque appel.

**Table des entrées** `{lab, route, méthode, payload, champ attendu}`, ordre
A → B → C :

- A : `singularity-lab/` (actions compile, quantum, plasticity, evolve_dynamic),
  `labs/liquid-nn/`, `cognition/cfr-strategy-lab/`, `labs/audio/seiyuu/`,
  `latent-space/`
- B : `labs/tot/`, `cognition/cove-oracle/`, `labs/diagnostics/`,
  `singularity-lab/` action swarm, `stream/tot/` (SSE : premier événement reçu)
- C : `labs/manga-lab/clean/`, `labs/manga-lab/translate/`, `labs/manga-voice/`,
  `labs/voice-cloning/`, `labs/s2s/`, `labs/soundscape/`,
  `labs/audio/seiyuu/ingest/`, `labs/spatial/depth/`, `labs/spatial/generate-3d/`,
  `labs/spatial/cinematic/`, `labs/video/fatezero/`

Le **champ attendu** est celui que la page lit (`audio_data`, `model_url`,
`results`…) : une route qui répond 200 avec le mauvais nom de champ est cassée
à l'écran, et c'est ce que l'audit du 2026-09-10 a montré.

**Pièces jointes** (`scripts/probe/fixtures/`) : planche manga PNG générée par
PIL (bulles, texte anglais, déterministe, ~30 Ko) ; WAV de 3 s de voix libre de
droits (~100 Ko, commité) ; MP4 de 1 s en 64×64 fabriqué à la volée si
`imageio-ffmpeg` est disponible, sinon FateZero est `SKIPPED` avec la raison.

**Mesures par entrée** : statut HTTP, latence, ΔBx, pic VRAM (`nvidia-smi`
avant/après), présence du champ attendu.

**Verdicts** : `OK` · `UNAVAILABLE` (503 **avec** message lisible — honnête, pas
un échec) · `BROKEN` (500, 4xx inattendu, ou 200 sans le champ) · `SKIPPED`.

**Mémoire GPU** : entre B et C, `keep_alive: 0` à Ollama ; entre deux labos C,
`POST labs/admin/release-models/`.

**Sortie** : `docs/analysis/<date>-labs-local-e2e.md` (table + environnement :
GPU, modèles, versions). Options `--only <lab>`, `--group A|B|C`,
`--no-release`, `--dry-run` (valide la table sans rien appeler). Hors CI, hors
pytest pour la mesure live.

## 3. Substitutions pour 8 Go (variables d'env)

| capacité | défaut | local 8 Go | labos |
|---|---|---|---|
| texte | Ollama `qwen3.8:27b` | `qwen2.5:7b-instruct` | B, traduction manga |
| VLM image | `Qwen3-VL-30B-A3B` | `Qwen/Qwen2-VL-2B-Instruct` (`LOCAL_VLM_MODEL_ID`) | manga translate, cinematic |
| VLM vidéo | `Qwen3-VL-8B` | `Qwen/Qwen2-VL-2B-Instruct` (`LOCAL_VIDEO_VLM_MODEL_ID`) | soundscape |
| diffusion | `FLUX.1-schnell` | `stabilityai/sd-turbo` (`LOCAL_DIFFUSION_MODEL`) | fatezero, inpaint, cinematic |
| TTS | XTTS v2 | inchangé | manga voice, voice lab, clonage |
| son | `audioldm-s-full-v2` | inchangé | soundscape |
| STT | `kyutai/stt-1b-en_fr` | inchangé | S2S |
| OCR | `trocr-base-handwritten` | inchangé — mesuré, pas corrigé | manga |
| profondeur | `depth-anything-small` | inchangé ; nuage/splats = numpy | spatial |

≈ 14 Go à télécharger ; `HF_HOME` sur `D:`. Jamais deux gros mixins en VRAM en
même temps. Un lab qui n'est utilisable qu'avec le gros modèle passe en
`UNAVAILABLE` avec cette raison, pas en `OK`.

## 4. Ce qui manque au moteur, et la règle pour le reste

**Connu avant la sonde :**

1. `release_models()` — `LazyLoadMixin._lazy_load` enregistre chaque attribut
   chargé dans `self._lazy_loaded` ; `release_models()` les remet à `None`,
   `gc.collect()`, `torch.cuda.empty_cache()`, rend la liste libérée et la VRAM
   restante. `FallbackInferenceAdapter` délègue à chaque adaptateur qui l'a.
   Exposé par `POST labs/admin/release-models/` (`IsAdminUser`).
2. Brain `/vision/manga/translate` — le handler compose via `MangaFlowService`
   au lieu d'appeler une méthode fantôme. Corrigé au dépôt, **non prouvé live**
   (pas de brain local) ; dit tel quel dans le rapport.

**Règle de tri pour ce que la première passe révélera :**

- câblage (nom de champ, forme de réponse, `isFormData`, ordre débit/travail,
  modèle mal nommé) → corrigé, avec test ;
- capacité absente ou modèle sans remplaçant crédible en 8 Go → la vue rend
  **503 avec message**, la page lit le drapeau d'indisponibilité ; verdict
  `UNAVAILABLE` ;
- traitement > ~2 min sur le poste → `OK` sur la pièce jointe minimale, temps
  par unité dans le rapport.

Chaque correctif = un commit ; sonde relancée sur le lab (`--only`) puis en
entier avant le rapport final.

## 5. Honnêteté du hub

- `GET labs/availability/` (`AllowAny`, cache 5 min) →
  `{ "<lab id>": { "available": bool, "reason": str | null } }`. Statique et
  sans chargement de modèle : `CapabilityRegistry.for_method(<capacité>)` vide
  → indisponible avec raison ; drapeaux de données existants
  (`video_rag_available`). Un modèle qui plante au chargement est dit par le
  503 de la vue, pas prédit ici.
- Table lab → capacités requises en un seul endroit (`api/labs/availability.py`),
  gardée par un test : chaque `id` du groupe C dans `labHubData.ts` y figure.
- `LabHubPage` interroge l'endpoint une fois ; carte indisponible = badge
  « Indisponible », cliquable. Les pages lourdes lisent le même endpoint sous la
  même clé de cache et affichent l'état honnête au lieu du formulaire.
- A et B ne déclarent rien : disponibles par construction.

## 6. Tests, livrables, hors périmètre

**Tests (TDD)** : `release_models()` (chargé → libéré, idempotent, délégation,
403 non-admin) ; `labs/availability/` (capacité sans moteur → `false` + raison ;
garde de déclaration ; badge/état côté front) ; brain translate sans
`AttributeError` ; un test de contrat (URL **et** champ) par correctif révélé,
plus un test de **solde** s'il touche la facturation ; `--dry-run` de la sonde en
pytest.

**Livrables** : cette spec ; le plan (writing-plans) exécuté commit par commit
dans un worktree ; le rapport `docs/analysis/<date>-labs-local-e2e.md` ; le
README des labs réécrit depuis le rapport ; TODO mis à jour ; une entrée mémoire
sur la pile 8 Go.

**Hors périmètre** : groupe D ; déploiement ; CI ; qualité des modèles
substitués ; le L4.

**Risques** : dépendances déclarées pour le brain mais absentes du venv
(`coqui-tts`) ; ~14 Go de téléchargements ; un mixin qui ne libère pas vraiment
sa VRAM — la sonde mesure `nvidia-smi` après chaque `release`, donc ça se voit.
