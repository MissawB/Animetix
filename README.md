# 🎭 Animetix: AI Sandbox & Interactive Games

[![CI](https://github.com/MissawB/Animetix/actions/workflows/ci.yml/badge.svg)](https://github.com/MissawB/Animetix/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.12+-blue.svg)](https://www.python.org/)
[![Django](https://img.shields.io/badge/Django-5.2-green.svg)](https://www.djangoproject.com/)
[![React](https://img.shields.io/badge/React-19_+_Vite_8-61DAFB.svg)](https://react.dev/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-pgvector-336791.svg)](https://github.com/pgvector/pgvector)
[![Neo4j](https://img.shields.io/badge/Neo4j-Knowledge_Graph-008CC1.svg)](https://neo4j.com/)
[![Google Cloud](https://img.shields.io/badge/Google_Cloud-Cloud_Run-4285F4.svg)](https://cloud.google.com/run)
[![Firebase](https://img.shields.io/badge/Google_Identity_Platform-GCIP-orange.svg)](https://cloud.google.com/identity-platform)

**Animetix** is an AI-powered game and discovery platform for Anime, Manga, Movies, and Video Games. It combines a retrieval pipeline over a semantic catalog and a Neo4j knowledge graph, a suite of interactive game modes, a Suwayomi-backed manga reader, and a set of experimental AI labs. The interface is fully bilingual (**French / English**), and the server renders a real text body for crawlers on the pages that carry original content.

Built on a **hexagonal architecture** — a pure domain layer, driven adapters, and a Django presentation layer wired by `dependency_injector` — the platform was deployed on **Google Cloud Platform** (a Cloud Run web service plus one L4 GPU "brain" serving text and vision), and it runs entirely on a workstation (SQLite + Ollama) for development.

> 🌙 **Production is offline since 2026-10-06.** The hosted deployment at `animetix.xyz` was shut down by choice: the services no longer answer, and the database, the container images, the buckets and the Suwayomi VM were deleted after full backups were taken off-cloud. The code is complete and runs locally. Bringing production back means rebuilding the images and restoring the data — see [Project Status](#%EF%B8%8F-project-status--known-limitations).

---

## 📌 Table of Contents

- [🎮 Game Suite](#-game-suite)
- [🔍 Search](#-search)
- [🧭 Explore & Manga Library](#-explore--manga-library-suwayomi)
- [🧪 The Ghost Labs (AI Sandbox)](#-the-ghost-labs-ai-sandbox)
- [💎 The Berrix Economy](#-the-berrix-economy)
- [🧠 Retrieval & Cognitive Architecture](#-retrieval--cognitive-architecture)
- [☁️ GCP Infrastructure](#%EF%B8%8F-gcp-infrastructure)
- [🚀 Getting Started](#-getting-started)
- [📂 Project Structure](#-project-structure)
- [📊 MLOps, Security & Observability](#-mlops-security--observability)
- [🧪 Running Tests](#-running-tests)
- [⚠️ Project Status & Known Limitations](#%EF%B8%8F-project-status--known-limitations)
- [📜 License](#-license)

---

## 🎮 Game Suite

Every mode below is routed, playable, and backed by a real domain service.

| Game Mode                       | Engine / Mechanics                | Description                                                                                                                                                                                                                                                                                                                |
| :--------------------------------| :----------------------------------| :---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| **Classic Game**                | Rank-based proximity scoring      | Hunt a secret work: each guess is ranked against the catalogue by shared tags, studio/source/decade/franchise structure, and recommendation overlap. Above a score threshold, the game reveals which signal earned the points. Search works in both languages, and difficulty sets the pool size, from the 50 best-known works (Easy) to the top 1 000 (Impossible). |
| **Akinetix**                    | Exact expected information gain   | Think of a media or character; the engine scores its whole attribute pool by closed-form EIG each turn and asks within a variety band of the best question. Questions are phrased from a curated lexicon, so an attribute with no lexicon entry is never asked — the lexicon, not the catalogue, bounds the question pool. |
| **Animinator (Oracle)**         | LLM Q&A with entity extraction    | Interrogate the AI Oracle about the catalogue. (The chain-of-verification engine lives in the labs — see Ghost Labs.)                                                                                                                                                                                                      |
| **The Forge (Creative Fusion)** | Diffusion image generation        | Merge two universes, art styles, or characters into a synthesized hybrid work. Published fusions go to the public **Theater**. Requires a GPU brain or a Vertex/Gemini image backend.                                                                                                                                       |
| **Vs Battle Arena**             | Two-advocate + judge LLM pipeline | Simulate hypothetical battles: two advocates argue from wiki-grounded tier statistics, a judge rules. The run goes through a long-call channel, so a multi-minute verdict is not cut off by the proxy timeout.                                                                                                             |
| **Vision Quest**                | Progressive image reveal          | Identify an anime or a character from fragments of an image.                                                                                                                                                                                                                                                               |
| **Sketchix** _(Beta)_           | Realtime drawing rooms            | Everyone redraws the same subject (a character, a cover, a manga panel) before the timer runs out. Hardcore mode distorts the reference. Players vote on the drawings: no encoder tested so far scores the *identity* of a line drawing reliably, so the AI scoring mode stays off until it is calibrated.                    |
| **Emoji Decode**                | Pre-generated emoji puzzle bank   | Decipher plot summaries rendered as emoji sequences, served from a pre-built artifact (no live inference).                                                                                                                                                                                                                 |
| **Blindtest**                   | Audio recognition                 | Name the anime from its opening/ending theme, optionally obscured by visual distortion filters, with bonus points for the artist or track number.                                                                                                                                                                          |
| **Quiz Who? (Guess-Who Duel)**  | Realtime duel (WebSockets)        | A live "Guess Who?" duel: narrow down the hidden character through attribute questions.                                                                                                                                                                                                                                    |
| **Covertest**                   | Cover recognition                 | Identify the manga from its cover art alone, with a limited number of attempts.                                                                                                                                                                                                                                            |
| **The Paradox**                 | Odd-one-out deduction             | Three works are drawn from the catalogue — one is an intruder from far outside the popularity band. Spot it.                                                                                                                                                                                                               |
| **Daily Challenge**             | Deterministic daily seed          | One shared daily target per universe, derived from the date — everyone races the same puzzle.                                                                                                                                                                                                                              |
| **World Boss Raids**            | Cooperative quiz ladder           | A code-named boss spawns each week; the community climbs an exponential ladder of timed, server-held relational questions to deal damage, ranked on a contributor leaderboard.                                                                                                                                             |
| **Duel Arena**                  | Realtime 1v1 + matchmaking        | Face another player head-to-head in a live anime-culture duel.                                                                                                                                                                                                                                                             |
| **Undercover / CodeManga**      | Realtime rooms (WebSockets)       | Join via room code or the public room list to play **Undercover** (find the intruder) or **CodeManga** (a Codenames variant).                                                                                                                                                                                              |

---

## 🔍 Search

* **Meta-Search:** Lexical lookup across the whole catalog — anime, manga, characters, and voice actors — filterable by type, ranked by popularity.
* **Image Search:** Upload a cover to identify a work, or a character portrait to identify a character. Backed by **CLIP** and **CCIP** encoders served by the GPU brain over a pgvector index.
* **Expert Nexus:** An agentic RAG pipeline that streams its reasoning live over Server-Sent Events. A semantic router classifies the query, specialized processors gather evidence (catalog retrieval, graph traversal, web research), a synthesizer composes the answer, and a judge rates its faithfulness before it is finalized.

---

## 🧭 Explore & Manga Library (Suwayomi)

Beyond the games, Animetix is a discovery and reading platform:

* **Explore Feed:** A composed recommendation feed — collaborative-filtering recommendations from a BigQuery ML job, a genre-affinity row derived from your favorites, and graph-based neighbours — over a cold-start floor of top-ranked titles and recent novelties that always renders.
* **Source Explorer:** Browse and search manga sources through a headless **Suwayomi-Server** backend, with each source's native filter tree rendered as interactive controls, plus a global search that fans out across every installed extension in parallel (a partial outage still returns the sources that answered).
* **Local catalog mirror:** The installed extensions, the sources they carry, and their icons are mirrored in our own database, so the four screens that need that list no longer wake the Suwayomi machine just to render. Refreshing the mirror is an explicit, authenticated gesture; a silent Suwayomi never overwrites it (an empty answer is indistinguishable from "no extension installed", so it is refused rather than trusted).
* **Multi-source works:** A catalogue entry can be linked to several manga sources with exactly one **active** — the one that decides what the detail page reads. Switching sources keeps `is_read` and drops the page-level position, which would otherwise be wrong; chapter counts for the other candidates are fetched without switching.
* **Library & Categories:** Organize works into custom categories (create, rename, reorder, delete), filter your library by category, and bookmark individual chapters.
* **Offline Reading:** Select whole chapter ranges with shift-click, queue them into a crash-resilient IndexedDB download queue with cross-tab locking, optionally re-encode pages to WebP at a chosen quality, and track progress from the navbar or the offline page. Server-side pre-downloads are also available.
* **Portable Backups:** Export your library keyed on a portable `(source, url)` work identity rather than the title, and re-import it anywhere. Restores run in a transaction, never delete, and never move reading progress backwards.

---

## 🧪 The Ghost Labs (AI Sandbox)

The **Ghost Labs** are research playgrounds. They are exploratory by nature — read [Project Status](#%EF%B8%8F-project-status--known-limitations) for which ones are wired end-to-end.

### 🧠 Cognitive Sandbox

* **Tree of Thoughts Visualizer:** Watch a beam search expand, score, and prune LLM reasoning branches in real time, one model call per node.
* **Swarm Consensus Arena:** Spawn multiple LLM agents with distinct personas, watch them debate a prompt across rounds, and reach a weighted semantic consensus. A **Minority Sentinel** re-examines dissenting agents; it ships in shadow mode, logging its verdicts to JSONL without altering the outcome.
* **CoVe Oracle:** A chain-of-verification agent that drafts an answer, generates its own verification questions, answers them independently, and revises the draft before responding.
* **Strategy Solver:** Iterative regret matching over a normal-form game, converging to an approximate equilibrium.
* **Liquid Neural Networks:** A continuous-time liquid time-constant ODE integrated with Runge-Kutta 4, run on randomly initialized weights as a dynamical-systems demonstration.
* **Quantum Cognition:** Genre preference modelled as a state vector, with Born-rule measurement and collapse.
* **Neuro-Symbolic Profile:** Formalize your player profile as **Z3 Theorem Prover** constraints derived from your stored feedback, with a Python fallback when the constraint set is unsatisfiable.

### 🎙️ Speech & Audio

* **Speech-to-Speech Live:** Converse with a real-time, bi-directional AI companion over raw WebSockets, powered by the **Gemini Multimodal Live API**.
* **Kyutai STT + XTTS-v2 cascade:** A self-hosted transcription and voice-synthesis path exposed by the brain service, available to backend callers.

### 🖼️ Vision, Video & 3D

Panel OCR and translation, video frame analysis, depth estimation and volumetric reconstruction were **measured end to end on a workstation GPU on 2026-09-12** (route → service → engine → the field the page reads) and hold up; anime style transfer (FateZero) does not fit in 8 GB and answers an honest 503 there. The full table, model substitutions and limits are in [Project Status](#%EF%B8%8F-project-status--known-limitations).

---

## 💎 The Berrix Economy

Animetix is **free to use**. GPU- and LLM-backed features are metered in **Berrix** (Bx), an in-app compute credit — **31 features** carry a Bx cost, including the Forge, visual-novel generation, graph expansion, Vs Battle, and most labs. Each price is anchored to a measured USD compute cost and the charged Bx is derived from it, so the margin floor holds on every call.

*   **Passive Mining**: Earn **+10 Bx** roughly every 3 minutes from the Power Station while a mining session is active.
*   **Power Station**: A wallet hub showing your balance, the active mining session, and a paginated, filterable transaction ledger.
*   **No Subscriptions**: Nothing is locked behind a paywall. Free-tier accounts get a daily AI-request quota; global rate limits apply to GPU endpoints.

---

## 🧠 Retrieval & Cognitive Architecture

Animetix separates domain rules from infrastructure using a hexagonal approach:

*   **One GPU service for text and vision.** The brain image (`deploy/Dockerfile.brain-baked`, with code-only rebuilds through `deploy/Dockerfile.brain-code`) serves Ollama text generation (`/generate`, `/stream_generate`, `/v1/embeddings`) **and** the visual modalities (CLIP/CCIP encoding, vision, video, audio, 3D, manga OCR) on the same L4, time-shared through a VRAM lease. A separate text image (`deploy/Dockerfile.llm`, `animetix-llm`) exists in the repo but was never deployed: a second L4 would only have added cost. `scripts/deploy/gcp/verify_text_serving.py` refuses a brain build that would drop the text routes.
*   **Tiered Inference**: A configurable adapter chain — the self-hosted GPU service first, then the **Gemini API**; local development routes to **Ollama**. The served tag has a single source of truth in the model registry (`backend/core/utils/local_models.py`, default `qwen3.8:27b`; production served the fine-tuned `otaku-qwen3.8:27b`) and is baked by the Dockerfile. Pinning it in the deployment manifest instead is exactly what once let the manifest drift from the image and return 404 on every generation while `/health` reported *online* — so the manifest deliberately leaves it unset. Short classification calls (moderation, routing) pass Ollama's native `think: false`, which took the router from 16 s to 4 s per call on the 27B.
*   **Hybrid Memory**: A **PostgreSQL + pgvector** store (with a SQLite brute-force fallback locally) alongside a **Neo4j** knowledge graph mapping studios, tags, people, and characters. Vector search powers image/character retrieval and the semantic text collections (populated since 2026-09-19, e.g. Undercover's word pairs). The text-RAG path ranks with a lexical TF-IDF index and lets a title found in another catalogue jump ahead of the results.
*   **Cross-Encoder Reranking**: An off-the-shelf `ms-marco-MiniLM` cross-encoder is available to score candidate passages, used by the offline ablation tooling.
*   **Dependency Injection**: Five `dependency_injector` containers wire views, services, and adapters across ~40 modules, so collaborators are injected and overridable in tests.

---

## ☁️ GCP Infrastructure

This section describes the architecture production ran on until it was taken down on **2026-10-06**. The deployment files are still in the repo; the cloud resources marked *deleted* must be recreated before anything can be redeployed.

* **Cloud Run:** The web service (`europe-west9`), plus **one** scale-to-zero L4 GPU service in `europe-west1`, `animetix-brain`, which served text (Ollama, the otaku 27B) **and** vision on the same card through a VRAM lease. The site was served on the custom domain **animetix.xyz** through a Cloudflare Worker proxy, because `europe-west9` offers no Cloud Run domain mapping. *Both services now accept internal traffic only, and every container image was deleted from Artifact Registry.* The brain images take about 1 h 40 to rebuild and push roughly 86 GB.
* **PostgreSQL + pgvector:** Cloud SQL until 2026-09-11, then **Neon** serverless Postgres. *Deleted on 2026-10-06 after a full `pg_restore`-verified dump.*
* **Neo4j Aura:** The managed knowledge graph (free tier, kept awake by a 48-hour keepalive job that is now paused).
* **Cloud Storage:** The catalogue, model weights and media lived in private buckets. *Deleted on 2026-10-07 after a verified off-cloud copy.* The third-party catalogue is not committed to this repository (see [Getting Started](#-getting-started)).
* **Compute Engine:** A small VM ran **Suwayomi-Server** behind Caddy, asleep by default and woken on demand. *Deleted.* `scripts/deploy/gcp/deploy_suwayomi.py` recreates it.
* **Google Identity Platform (GCIP):** User registration and login via the Firebase Web SDK with custom DRF JWT validation. **Google** sign-in is the enabled OAuth provider; additional providers are scaffolded but not configured.
* **Cloud Run Jobs & Cloud Scheduler:** Catalog synchronization, RLHF sensors, periodic manga-update checks and MLOps pipelines, replacing a Celery Beat deployment. `deploy/deployments.yaml` declares them and carries the *reason* each job is scheduled the way it is. It records intent: it was never applied automatically, and parts of it drifted from what actually ran. *All eight Scheduler triggers are paused.*
* **Secret Manager:** Credentials — database, Neo4j Aura, Hugging Face, Gemini and more — are mounted as secret references rather than baked into images.

---

## 🚀 Getting Started

### 📋 Prerequisites

* Python 3.12+
* Node.js `^20.19` or `>=22.12` (required by Vite 8)
* Docker & Docker Compose
* *Optional:* GCP credentials & Firebase config.
* *Optional:* [Ollama](https://ollama.com/) for local LLM inference.
* *Optional:* A local [Suwayomi-Server](https://github.com/Suwayomi/Suwayomi-Server) for the manga explorer, reader, and offline library.

### 🐳 Run with Docker (Development Mode)

1. **Clone the Repository:**
   ```bash
   git clone https://github.com/MissawB/Animetix.git
   cd Animetix
   ```
2. **Configure Environment:**
   ```bash
   cp .env.example .env
   ```
3. **Spin up containers:**
   ```bash
   docker-compose -f deploy/docker-compose.yml up --build
   ```

   Access the unified SPA on `http://localhost:8000`.

### 🐍 Manual Development Setup

1. **Backend (Headless Django Server):**
   ```bash
   python -m venv .venv
   source .venv/bin/activate  # On Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   # Contributors who run the test suite also need the dev tooling:
   #   pip install -r requirements-dev.txt

   # Initialize SQLite database and media
   python backend/api/manage.py migrate
   python backend/api/manage.py seed_achievements
   python backend/api/manage.py sync_catalog
   python backend/api/manage.py runserver
   ```

   > **The catalogue is not in this repository.** `sync_catalog` loads the processed JSON files from `data/processed/`, which are derived from third-party sources (AniList, TMDB, IGDB…) and were removed from git on 2026-09-11. Rebuild them with the ingestion scrapers under `backend/pipeline/` (`anime/`, `manga/`, `movies/`, `games/`, `characters/`). TMDB and IGDB need your own API keys. Without the catalogue the server starts, but games and search have nothing to draw from.
2. **Frontend (React SPA):**
   ```bash
   cd frontend
   npm install
   npm run dev
   ```

   The React Vite server runs on `http://localhost:5173` and proxies calls to the backend on port 8000.

> **Note:** `requirements.txt` is the full development set. The deployed images use split lockfiles — `requirements-web.txt` (web service), `requirements-brain.txt` (both GPU images: `Dockerfile.brain` for vision, `Dockerfile.llm` for text), and `requirements-dataflow.txt` (pipelines). Heavy dependencies such as `diffusers` and `coqui-tts` ship only in the brain image; the LLM image bakes its Ollama model tags at build time. Training-only imports (`unsloth`, `ragas`) are declared in no lockfile on purpose — they belong to the one-shot GPU scripts.

---

## 📂 Project Structure

```text
Animetix/
├── backend/                # Headless Django API & Orchestration
│   ├── core/               # Pure Domain Layer (Entities, Ports, Services)
│   │   ├── domain/         # Business domain logic (Akinetix, Swarm, LNN)
│   │   ├── ports/          # Abstract boundary interfaces (InferencePort)
│   │   └── utils/          # Model registry & shared security utilities
│   ├── adapters/           # Infrastructure Layer (Driven Adapters)
│   │   ├── persistence/    # pgvector, Neo4j and Suwayomi adapters
│   │   └── inference/      # Google GenAI, Brain API and Ollama adapters
│   ├── pipeline/           # Ingestion, vector client, Neo4j client, MLOps
│   └── api/                # Presentation Layer, split by domain
│       └── animetix/       # api/ (core, labs, games), consumers/, containers/, seo/
├── frontend/               # React Single Page Application (TypeScript + Vite)
│   ├── public/locales/     # fr / en translation bundles
│   ├── src/
│   │   ├── pages/          # Decoupled Page Components (Games, Labs)
│   │   ├── store/          # Zustand Global Stores
│   │   ├── i18n/           # i18next setup
│   │   └── features/       # Functional modules (Auth, Companion, Labs)
│   └── vite.config.ts
├── deploy/                 # Docker Compose, GCP templates & deployment configurations
│   ├── deployments.yaml    # Single declarative source for every deploy target
│   ├── Dockerfile          # Web service
│   ├── Dockerfile.brain-*  # GPU brain: otaku base → baked weights → code layer
│   ├── Dockerfile.llm      # Separate GPU text service (never deployed)
│   ├── run/                # Reference Knative manifest of the served brain
│   └── suwayomi/           # GCE VM: Caddy, compose, idle shutdown
├── docs/                   # specs/, plans/, HISTORY.md, runbooks, audits
└── tests/                  # Pytest Unit, Integration, and E2E (Playwright) suites
```

---

## 📊 MLOps, Security & Observability

* **Prompt Sanitization:** Context is sanitized on ingestion into the vector store and the graph, and on the Companion chat path.
* **Guardrails:** User input passes an LLM moderation check before reaching generation (`GUARDRAIL_MODEL_NAME`). The code default is a small `qwen2.5:1.5b-instruct`. Production used the 27B itself from 2026-09-20, because the 1.5B was measured flagging harmless questions. A CPU pre-filter stage sits in front of it with three modes — `on`, `shadow`, `off` — so a new rule can be measured on real traffic before it is allowed to block anything.
* **Crawler-facing rendering:** The server fills `<div id="root">` with the page's real headings and prose before React mounts. The text is composed from the *same* i18n keys the page displays — never written separately — because a server body that diverges from the rendered page is cloaking. 14 pages are wired, ~2 850 words FR / ~2 700 EN, with guards against shipping an unsubstituted `{{variable}}` to a robot.
* **Telemetry & Tracing:** RAG decision steps and agent actions are instrumented as OpenTelemetry spans, intended for export to Google Cloud Trace.
* **Feedback Logging:** User preferences and corrections are captured as preference pairs for later fine-tuning, and an RLHF sensor job aggregates them on a schedule.
* **Transparency Hub:** A public page reporting embedding drift (Kolmogorov–Smirnov test against a stored baseline) and community satisfaction computed from real feedback rows, degrading to "insufficient data" rather than inventing numbers.

---

## 🧪 Running Tests

### Unit & Integration Suite

With the virtual environment active (an **80%** coverage gate is enforced as a hard gate in CI):

```bash
pytest
```

### End-to-End User Journeys (Playwright)

The e2e suite lives in the frontend and runs against a mocked backend API (no
live Django/GPU needed):

```bash
cd frontend && npm run test:e2e
```

---

## ⚠️ Project Status & Known Limitations

Animetix is a solo research project, and parts of it are ahead of others. This section is deliberately specific so that nothing above reads as a promise the code does not keep.

**Production shutdown (2026-10-06).** The hosted service was taken offline by choice, to stop cloud spending:

* `animetix-web` and `animetix-brain` accept internal traffic only, so `animetix.xyz` answers 404. All Cloud Scheduler triggers are paused.
* Deleted, after verified off-cloud backups: the Neon database (custom-format dump, 69 tables, migrations up to `0071`), every Artifact Registry image, the seven GCS buckets (catalogue, model weights, media) and the Suwayomi VM.
* The last served web build is commit `60112af`. A relaunch needs: a new Postgres restored from the dump, the buckets re-uploaded, the brain chain rebuilt (`brain-otaku` → `brain-baked` → `brain-code`), the web image rebuilt, and the Neo4j Aura instance resumed (a free instance is paused after 3 idle days and deleted after 30 days paused).
* GitHub Actions has been blocked by account billing since 2026-09-09, so CI runs fail with zero steps. The suites still pass locally.

Everything below describes the system as it was measured while it was live.

**Every lab was measured end to end on a workstation on 2026-09-12 — here is the table, copied from the measurement, not from memory.**

Source: [`docs/analysis/2026-09-11-labs-local-e2e.md`](docs/analysis/2026-09-11-labs-local-e2e.md), produced by [`scripts/probe/labs_e2e.py`](scripts/probe/labs_e2e.py) — a replayable probe that hits every lab route over HTTP with real attachments (a drawn manga page, a synthetic voice, a 1-second clip), checks that the response carries the field the page reads, and measures latency, Berrix and VRAM. Workstation: RTX 4060 Laptop, 8 GB, with 8-GB substitutes (`qwen2.5:7b-instruct`, `Qwen2-VL-2B-Instruct`, `sd-turbo`). `OK` means the chain works and the screen gets its field — **it says nothing about the quality of the substitute models**, and nothing about the deployed GPU service, which was not woken.

| lab | verdict on the workstation | note |
|---|---|---|
| Compiler, Quantum, Synaptic, Liquid NN, Strategy, Seiyuu, Latent Space | OK | CPU / committed data; Latent Space now depends on the GCS-hydrated `data/artifacts/` (removed from the repo on 2026-09-11) |
| Tree of Thoughts, CoVe, Neural Diagnostics, Swarm | OK | text via Ollama; ToT ~76 s on a 7B |
| Manga Lab (clean, translate), Spatial Lab (depth, 3D), Cinematic Reconstruction | OK | |
| Voice Lab / Audio Lab (voice cloning), Speech-to-Speech, Soundscape | OK | XTTS, Kyutai STT, AudioLDM loaded in-process; 1–2 min cold |
| Manga Voice | OK with a reserve | outside production the view returns a **simulated** result by design (the real chain is a GCP workflow); the 202 + `task_id` contract is what was measured |
| Voice-profile ingest | UNAVAILABLE (503) | YouTube refuses the download (403) — an external source, now reported honestly instead of a 500 |
| Video Lab (FateZero style transfer) | UNAVAILABLE (503) on 8 GB — **OK on the L4 since 2026-09-17** | the "CUDA out of memory" on both cards was an infinite recursion in the cross-frame attention processor, fixed; the L4 renders 8 frames in ~8 min; before the first pass the view returned 200 with an empty URL **and charged** |

Ten code defects were found by the measurement and fixed on the way (details in the report): a usage schema that rejected what Ollama 0.33 sends (every text call lost 88 s), a video-description mixin reading an attribute only another adapter has, style transfer billing an empty video, a soundscape "first frame" that was 10 KB of MP4 handed to PIL, lazy loaders that never reloaded after a release, a Kyutai processor fed its audio in the wrong parameter. A static `GET /api/v1/labs/availability/` now tells the Forge hub and each heavy page which labs no configured engine can serve.

**The wiring repair of 2026-09-10 that preceded this measurement:**

The cause was finally identified by comparing what the frontend calls against Django's **actual** URL table (a resolver dump, 388 patterns) instead of against this README. It was not the GPU, and it was not one bug:

* **Spatial Lab (Image-to-3D)** and **Cinematic Volumetric Reconstruction** posted to `/api/v1/spatial-lab/…`, which nothing serves — Django exposes `labs/spatial/…`. Both also named the file field wrong (`image_file`/`video_file` against the `image`/`video` the views read), so fixing only the path would have traded a 404 for a 400.
* **Video Lab (style transfer)** posted to `labs/video/`, which is the read-only **metadata** view — a 405. The style transfer lives at `labs/video/fatezero/`, and nothing called it.
* **Audio Lab** posted to `labs/audio/process/`, an endpoint that never existed. The page was building a voice-cloning payload and force-casting it (`as unknown as`); it now calls `labs/voice-cloning/`, which is real.
* **Spatial Lab (depth estimation)** was the same kind of gap: `estimate_depth` existed on the port and both adapters, but **no view exposed it**. A route was added (`labs/spatial/depth/`), priced and throttled like its neighbours.
* **Self-Evolving Compiler** charged Berrix *before* checking its kernel whitelist, and the field was pre-filled with a name that isn't on it — so a visitor's first click cost 20 Bx and returned 400. The check now runs first, and the field is a dropdown of the three served kernels.

A guard test (`tests/api/labs/test_lab_request_paths.py`) now resolves every `/api/v1/` path the labs call against the real urlconf, so this class of drift fails CI in either direction.

**What this pass left unproven** was the deployed GPU service itself, which serves other, larger models on another card. The L4 passes below closed that gap (12 of 12 routes OK on 2026-09-17).

**What the L4 loads, and in what order** _(designed 2026-09-12, **measured on a real L4 on 2026-09-12 and 2026-09-17, rolled out to `animetix-brain` on 2026-09-18** (revision `00018-nmz`, image `brain:otaku27b-lease`); design in [`docs/specs/2026-09-12-gpu-lease-design.md`](docs/specs/2026-09-12-gpu-lease-design.md), workstation pass in [`docs/analysis/2026-09-12-labs-gpu-lease.md`](docs/analysis/2026-09-12-labs-gpu-lease.md), L4 passes in [`docs/analysis/2026-09-12-brain-l4-lease.md`](docs/analysis/2026-09-12-brain-l4-lease.md))_

The workstation measurement above hid a second problem: the production defaults never fit the served GPU. The resident text model (`otaku-qwen3.8:27b`, Q4_K_M, ctx 4096) takes **18.4 GB of the L4's 24 GB** (measured), and the default vision and diffusion models (`Qwen3-VL-30B-A3B` ≈ 60 GB, `FLUX.1-schnell` fp16 ≈ 34 GB) could never load next to it — every lab touching a VLM or diffusion was dead in production by model choice, not by hardware. The answer is **time-sharing, inside the engine**: a VRAM lease (`backend/adapters/inference/gpu_budget.py`, one per process) wraps the loading *and* the execution of every capability, evicts the least-recently-used resident when the next model does not fit, and asks Ollama to unload the 27B only when a big model needs its room. Measured on the L4: the 27B comes back on the next text call in **25–30 s** (not the ~2 min the design assumed). Without CUDA the lease is a strict no-op, so tests and CPU hosts are untouched.

| capability | model on the L4 (chosen by the brain image's `ENV`, not by code defaults) | declared → measured VRAM |
|---|---|---|
| text (resident by default) | `otaku-qwen3.8:27b` Q4_K_M, ctx 4096 | 17 700 → **18 356 MB** |
| video VLM | `Qwen/Qwen3-VL-8B-Instruct` fp16 (the code default; measured working) | 17 000 → **16 864 MB** |
| image VLM + detector | `HuggingFaceTB/SmolVLM-Instruct` + `google/owlv2-base-patch16-ensemble` | 5 700 → **4 586 MB** |
| image diffusion (bubble inpaint, image→anime, generation) | `black-forest-labs/FLUX.1-schnell` quantised **nf4** at load (`DIFFUSION_QUANT=nf4`); the three pipelines share their components (`from_pipe`) | 12 000 → **≈ 4 536 MB at rest** (the declared figure covers the working set); first load ~11 min through gcsfuse, then image→anime in 32 s |
| video diffusion (FateZero) | `stabilityai/sdxl-turbo` fp16 — the only UNet family the cross-frame attention processor fits | 7 000 → ≈ 0 at rest (CPU-offloaded pipeline), an 8-frame video in 480 s |
| XTTS, AudioLDM, Kyutai STT, TrOCR, depth | unchanged | 1 874 / 748 / ≈ 2 280 / ≈ 0 / 468 MB (depth corrected to 500 in the table) |

Rules: eviction is plain least-recently-used over whatever is resident, and the table is what keeps it sane — a test refuses any "27B + one small" pair above the planning ceiling of 22 000 MB (activations, fragmentation), so a small model never *needs* the 27B's room and only a **big** one ever forces it out; one big model at a time; a capability held by a running inference is never evicted; the cost table lives in one place (`GPU_COSTS_MB`, `backend/core/utils/local_models.py`, keyed by model name) and another test checks the brain image's `ENV` against it. A model heavier than declared fails at load with a 503 naming the capability — and the table gets corrected. The residents and the journal are readable on the brain (`GET /gpu-budget`, API key) and on the web (`GET /api/v1/labs/admin/gpu-budget/`, admin); the brain's `INFO` log lines never reach Cloud Logging, which is why the route exists.

**What the L4 measurement found, and fixed** (all four predate this work): FateZero's cross-frame attention processor called *itself* after being installed on the UNet — the "10 GiB" out-of-memory on any card was an infinite recursion, not a cost; `torchaudio` was missing from the brain lockfile (an extra of `coqui-tts`), so XTTS and speech-to-speech answered 500; the video VLM loaded a Qwen3-VL through the Qwen2-VL class ("size mismatch") and returned the failure as a 200 description; XTTS mistook the bucket's `/mnt/models/xtts_v2/` (one `dummy.txt`) for a model. Third pass on the L4: **11 of 12 routes OK**; the fourth pass (2026-09-17, after accepting the gated FLUX licence and pre-filling the bucket from the workstation, since gcsfuse cannot write 9 GB shards) closed the last one — **12 of 12**. It also found that a load failing *after* allocating left orphan VRAM the lease could not reclaim (the 27B never came back until a restart), and that `sentencepiece` was missing; both fixed.

**What it costs, and what stays manual.** Cloud Run's filesystem is in memory and gcsfuse reads at ~60 MB/s whatever the read size (measured 2026-09-20: 76 s per 4.4 GB shard), so since 2026-09-21 **all Hugging Face weights are baked into the brain image** (`deploy/Dockerfile.brain-baked` + `deploy/cloudbuild.brain-baked.yaml`, ~85 GB, 1 h 37 to build, ~24 min to import on first deploy): Qwen3-VL-8B loads in 14 s instead of 4 min 34, the soundscape lab went from 831 s to 59 s, FateZero from 510 s to ~85 s. Code-only rebuilds go through `deploy/cloudbuild.brain-code.yaml` (FROM `baked-N`, ~20 min); the served environment is `deploy/run/animetix-brain.service.yaml`. The bucket held the manga OCR, XTTS, `TORCH_HOME` and the CUDA JIT cache (which cuts the cold start from 3 min 18 to 1 min 30). A rebuild from `deploy/Dockerfile.brain` would drop Ollama and the text routes — `verify_text_serving.py` guards that. The GPU lease counts and unloads everything Ollama holds (guardrail tiers included) and waits for Ollama to finish unloading before measuring; the guardrail is the 27B itself. Known limit: the async text stream (`astream_generate`) is not leased.

**Implemented but dormant:**

* **Character image search** — the CCIP index exists but was never fully built (~35k portraits), so character lookups may return "index not built". The backfill job is resumable; the run is deferred on purpose while GPU spend is held down.
* **Video-segment retrieval** — the temporal index has no production writer; the UI correctly shows it as upcoming.
* **Minority Sentinel** — `SWARM_SENTINEL_MODE` defaults to `shadow`: it logs its verdicts but does not overturn a consensus.
* **Forge VN** — the backend generates linear (non-branching) visual-novel scripts, but the page still renders mock scenes; its real fetch is commented out.
* **Akinetix RL** — removed on 2026-09-20: the mode was a training simulator with no learned policy that never narrowed its candidate pool; `/akinetix-expert/` now redirects to Akinetix.
* **Otaku fine-tune** — a QLoRA adapter on the 27B, served through Ollama as `otaku-qwen3.8:27b` until the shutdown. It is guarded end to end: checkpoints land in a quarantine repo and the canonical one waits for an explicit GO, an evaluation barrier must return a verdict, and a NaN/Inf check refuses an adapter before it can reach anyone. Honest result: it learned the *form* of an anime-expert answer, not more *knowledge*. It improves recall on its held-out synthetic split (0.331 → 0.431), but on the repository's independently written gold set (`data/mlops/gold_dataset.json`, 77 questions) it scores 0.340 against 0.471 for the base model. The adapter is public: [`MissawB/otaku-qwen38-27b-adapter`](https://huggingface.co/MissawB/otaku-qwen38-27b-adapter). An earlier run diverged silently and cost ~25 h of GPU for nothing. The cause was found (a bnb-4bit repack in fp16 against a bf16 recipe), and the launcher now aborts a diverging run.
* **Cloud Armor and CMEK** — present as deployment templates; not applied to the live project.
* **Manga source-health probe** — the backend can check whether a favourited manga's source still serves it (a real round-trip to Suwayomi, not a cache read), but no page calls it yet; the intended entry point is the work-detail view, outside the Library page.

**Deployment and scheduled work:**

* Production was **manual-deploy only** (`gh workflow run ci.yml -f deploy_to_prod=true`, or Cloud Build directly while Actions is blocked); a push never deploys, and a green push is not evidence that anything shipped.
* The deploy workflow builds **only the web image**. The brain images (`deploy/cloudbuild.brain-*.yaml`) and the Suwayomi VM are built and deployed by hand, so a dependency added for a brain feature does not reach production through the normal deploy — the workflow stays green while the feature is dead.
* `animetix-data-ingestion` is **unscheduled**: it never once completed, failing ~50 s in on a directory no step creates, then running to a one-hour timeout across four retries every night. Re-enabling it needs a persistent destination first, not just a `makedirs` — a Cloud Run job's disk is ephemeral and the path is wrong by one level.
* `animetix-maintenance-mlops` (weekly, Monday 05:00) no longer regenerates the world map (2026-09-12): the graph only changes on a manual `sync_graph`, which now regenerates the map itself after a successful sync, waking the brain L4 once for the summaries; the cached map never expires. Retries stay capped at 0; the OOM in the regression-benchmark step is still open.

**Search-engine indexing:** AdSense refused the site on 2026-09-06 for "low-value content" — measurably so: the server returned an empty `<body>` on all 12 154 sitemap URLs, while the `<head>` had been complete since 2026-08-24, which is exactly why the existing probe read green. Media detail pages are now `noindex,follow` and out of the sitemap by default (`MEDIA_PAGES_INDEXABLE`), since their only text is a third-party synopsis; the ~154 original pages are no longer drowned by 6 000 of them. One trap worth knowing on this deployment: **no 404 is a 404** — `LocaleMiddleware` rewrites it to a 302 into the SPA catch-all, which answers 200 `text/html`. Deleted sitemaps therefore return an explicit `410 Gone`.

---

## 📜 License

Licensed under the [Apache License 2.0](LICENSE).

---

*Developed with ❤️ by the **Animetix Team** - 2026*
