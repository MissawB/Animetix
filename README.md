# 🎭 Animetix: AI Sandbox & Interactive Games

[![CI](https://github.com/MissawB/Animetix/actions/workflows/ci.yml/badge.svg)](https://github.com/MissawB/Animetix/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.12+-blue.svg)](https://www.python.org/)
[![Django](https://img.shields.io/badge/Django-5.2-green.svg)](https://www.djangoproject.com/)
[![React](https://img.shields.io/badge/React-TypeScript-61DAFB.svg)](https://react.dev/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-pgvector-336791.svg)](https://github.com/pgvector/pgvector)
[![Neo4j](https://img.shields.io/badge/Neo4j-Knowledge_Graph-008CC1.svg)](https://neo4j.com/)
[![Google Cloud](https://img.shields.io/badge/Google_Cloud-Cloud_Run-4285F4.svg)](https://cloud.google.com/run)
[![Firebase](https://img.shields.io/badge/Google_Identity_Platform-GCIP-orange.svg)](https://cloud.google.com/identity-platform)

**Animetix** is an AI-powered game and discovery platform for Anime, Manga, Movies, and Video Games. It combines a retrieval pipeline over a semantic catalog and a Neo4j knowledge graph, a suite of interactive game modes, a Suwayomi-backed manga reader, and a set of experimental AI labs.

Built on a **hexagonal architecture** — a pure domain layer, driven adapters, and a Django presentation layer wired by `dependency_injector` — the platform deploys to **Google Cloud Platform** and keeps a lightweight local fallback (SQLite + Ollama) for development.

🌐 Production deployment: **[animetix.xyz](https://animetix.xyz)** — see [Project Status](#%EF%B8%8F-project-status--known-limitations) before assuming a feature is live.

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

| Game Mode                       | Engine / Mechanics                | Description                                                                                                                                                                                                                    |
| :--------------------------------| :----------------------------------| :-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| **Classic Game**                | Rank-based proximity scoring      | Hunt a secret work: each guess is ranked against the catalogue by shared tags, studio/source/decade/franchise structure, and recommendation overlap. Above a score threshold, the game reveals which signal earned the points. |
| **Akinetix**                    | Exact expected information gain   | Think of a media or character; the engine scores its whole attribute pool by closed-form EIG each turn and asks within a variety band of the best question.                                                                    |
| **Akinetix RL**                 | Bayesian belief updating          | An alternate front-end over the same guessing engine, themed around an agent narrowing its candidate set.                                                                                                                      |
| **Animinator (Oracle)**         | LLM Q&A with entity extraction    | Interrogate the AI Oracle about the catalogue. (The chain-of-verification engine lives in the labs — see Ghost Labs.)                                                                                                          |
| **The Forge (Creative Fusion)** | Diffusion image generation        | Merge two universes, art styles, or characters into a synthesized hybrid work. Requires a GPU brain or a Vertex/Gemini image backend.                                                                                          |
| **Vs Battle Arena**             | Two-advocate + judge LLM pipeline | Simulate hypothetical battles: two advocates argue from wiki-grounded tier statistics, a judge rules.                                                                                                                          |
| **Emoji Decode**                | Pre-generated emoji puzzle bank   | Decipher plot summaries rendered as emoji sequences, served from a pre-built artifact (no live inference).                                                                                                                     |
| **Blindtest**                   | Audio recognition                 | Name the anime from its opening/ending theme, optionally obscured by visual distortion filters, with bonus points for the artist or track number.                                                                              |
| **Quiz Who? (Guess-Who Duel)**  | Realtime duel (WebSockets)        | A live "Guess Who?" duel: narrow down the hidden character through attribute questions.                                                                                                                                        |
| **Covertest**                   | Cover recognition                 | Identify the manga from its cover art alone, with a limited number of attempts.                                                                                                                                                |
| **The Paradox**                 | Odd-one-out deduction             | Three works are drawn from the catalogue — one is an intruder from far outside the popularity band. Spot it.                                                                                                                   |
| **Daily Challenge**             | Deterministic daily seed          | One shared daily target per universe, derived from the date — everyone races the same puzzle.                                                                                                                                  |
| **World Boss Raids**            | Cooperative quiz ladder           | A code-named boss spawns each week; the community climbs an exponential ladder of timed, server-held relational questions to deal damage, ranked on a contributor leaderboard.                                                 |
| **Duel Arena**                  | Realtime 1v1 + matchmaking        | Face another player head-to-head in a live anime-culture duel.                                                                                                                                                                 |
| **Undercover / CodeManga**      | Realtime rooms (WebSockets)       | Join via room code or the public room list to play **Undercover** (find the intruder) or **CodeManga** (a Codenames variant).                                                                                                  |

---

## 🔍 Search

* **Meta-Search:** Lexical lookup across the whole catalog — anime, manga, characters, and voice actors — filterable by type, ranked by popularity.
* **Image Search:** Upload a cover to identify a work, or a character portrait to identify a character. Backed by **CLIP** and **CCIP** encoders served by the GPU brain over a pgvector index.
* **Expert Nexus:** An agentic RAG pipeline that streams its reasoning live over Server-Sent Events. A semantic router classifies the query, specialized processors gather evidence (catalog retrieval, graph traversal, web research), a synthesizer composes the answer, and a judge rates its faithfulness before it is finalized.

---

## 🧭 Explore & Manga Library (Suwayomi)

Beyond the games, Animetix is a discovery and reading platform:

* **Explore Feed:** A composed recommendation feed — collaborative-filtering recommendations from a BigQuery ML job, a genre-affinity row derived from your favorites, and graph-based neighbours — over a cold-start floor of top-ranked titles and recent novelties that always renders.
* **Source Explorer:** Browse and search manga sources through a headless **Suwayomi-Server** backend, with each source's native filter tree rendered as interactive controls, plus a global search that fans out across every installed extension in parallel.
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

Panel OCR and translation, video frame analysis and style transfer, depth estimation, and volumetric reconstruction all have backend implementations, but their browser paths are **not currently functional** — see [Project Status](#%EF%B8%8F-project-status--known-limitations).

---

## 💎 The Berrix Economy

Animetix is **free to use**. GPU- and LLM-backed features are metered in **Berrix** (Bx), an in-app compute credit — roughly 33 features carry a Bx cost, including the Forge, visual-novel generation, graph expansion, Vs Battle, and most labs.

*   **Passive Mining**: Earn **+10 Bx** roughly every 3 minutes from the Power Station while a mining session is active.
*   **Power Station**: A wallet hub showing your balance, the active mining session, and a paginated, filterable transaction ledger.
*   **No Subscriptions**: Nothing is locked behind a paywall. Free-tier accounts get a daily AI-request quota; global rate limits apply to GPU endpoints.

---

## 🧠 Retrieval & Cognitive Architecture

Animetix separates domain rules from infrastructure using a hexagonal approach:

*   **Tiered Inference**: A configurable adapter chain. Production routes to the self-hosted GPU **brain service** first and falls back to the **Gemini API**; local development routes to **Ollama**. Local small models are Qwen-family, pinned in a central model registry.
*   **Hybrid Memory**: A **PostgreSQL + pgvector** store (with a SQLite brute-force fallback locally) alongside a **Neo4j** knowledge graph mapping studios, tags, people, and characters. Vector search currently powers image/character retrieval; the text-RAG path ranks with TF-IDF.
*   **Cross-Encoder Reranking**: An off-the-shelf `ms-marco-MiniLM` cross-encoder is available to score candidate passages, used by the offline ablation tooling.
*   **Dependency Injection**: Five `dependency_injector` containers wire views, services, and adapters across ~40 modules, so collaborators are injected and overridable in tests.

---

## ☁️ GCP Infrastructure

Production runs on managed Google Cloud services:

* **Cloud Run:** The web service (`europe-west9`) and a scale-to-zero GPU "brain" service for heavy inference (`europe-west1`, L4), served on the custom domain **animetix.xyz** through a Cloudflare Worker proxy.
* **Cloud SQL (PostgreSQL 15 + pgvector):** The production database, in `europe-west9`. (Neon serverless Postgres is used for local development.)
* **Neo4j Aura:** The managed knowledge graph.
* **Google Identity Platform (GCIP):** User registration and login via the Firebase Web SDK with custom DRF JWT validation. **Google** sign-in is the enabled OAuth provider; additional providers are scaffolded but not configured.
* **Cloud Run Jobs & Cloud Scheduler:** Serverless catalog synchronization, RLHF sensors, and MLOps pipelines, replacing a Celery Beat deployment.
* **Secret Manager:** Credentials — database, Neo4j Aura, Hugging Face, Gemini and more — are mounted as secret references rather than baked into images.

---

## 🚀 Getting Started

### 📋 Prerequisites

* Python 3.12+
* Node.js 18+ (for frontend development)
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
2. **Frontend (React SPA):**
   ```bash
   cd frontend
   npm install
   npm run dev
   ```

   The React Vite server runs on `http://localhost:5173` and proxies calls to the backend on port 8000.

> **Note:** `requirements.txt` is the full development set. The deployed images use split lockfiles — `requirements-web.txt` (web service), `requirements-brain.txt` (GPU inference), and `requirements-dataflow.txt` (pipelines). Heavy dependencies such as `diffusers` and `coqui-tts` ship only in the brain image.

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
│       └── animetix/       # api/ (core, labs, games), consumers/, containers/
├── frontend/               # React Single Page Application (TypeScript + Vite)
│   ├── src/
│   │   ├── pages/          # Decoupled Page Components (Games, Labs)
│   │   ├── store/          # Zustand Global Stores
│   │   └── features/       # Functional modules (Auth, Companion, Labs)
│   └── vite.config.ts
├── deploy/                 # Docker Compose, GCP templates & deployment configurations
│   └── deployments.yaml    # Single declarative source for every deploy target
├── docs/                   # Specification plans and historical architecture docs
└── tests/                  # Pytest Unit, Integration, and E2E (Playwright) suites
```

---

## 📊 MLOps, Security & Observability

* **Prompt Sanitization:** Context is sanitized on ingestion into the vector store and the graph, and on the Companion chat path.
* **Guardrails:** User input passes an LLM moderation check before reaching generation. A dedicated small-model moderation tier is implemented and can be pointed at a smaller engine via `GUARDRAIL_MODEL_NAME`.
* **Telemetry & Tracing:** RAG decision steps and agent actions are instrumented as OpenTelemetry spans, intended for export to Google Cloud Trace.
* **Feedback Logging:** User preferences and corrections are captured as preference pairs for later fine-tuning, and an RLHF sensor job aggregates them on a schedule.
* **Transparency Hub:** A public page reporting embedding drift (Kolmogorov–Smirnov test against a stored baseline) and community satisfaction computed from real feedback rows, degrading to "insufficient data" rather than inventing numbers.

---

## 🧪 Running Tests

### Unit & Integration Suite

With the virtual environment active (a **76%** coverage gate is enforced as a hard gate in CI):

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

**Not currently functional in the browser** — these labs have backend implementations but broken request paths (URL or payload mismatches, unresolved dependency wiring), and will error if invoked:

* Voice Lab (zero-shot cloning), Manga Voice Lab
* Manga Lab (panel segmentation / OCR / translation)
* Video Lab (frame analysis & style transfer)
* Spatial Lab (depth estimation, point-cloud export)
* Cinematic Volumetric Reconstruction (the viewer is a placeholder)
* Self-Evolving Compiler (only three hardcoded kernels are reachable; the LLM path is not wired to the UI)
* Vision Quest (the game route resolves the wrong service)

**Implemented but dormant:**

* **Character image search** — the CCIP index exists but was never fully built, so character lookups may return "index not built".
* **Video-segment retrieval** — the temporal index has no production writer; the UI correctly shows it as upcoming.
* **Minority Sentinel** — ships in shadow mode: it logs its verdicts but does not overturn a consensus.
* **Forge VN** — the backend generates linear (non-branching) visual-novel scripts; the page currently renders mock scenes.
* **Akinetix RL** — no reinforcement-learning policy is trained or served; the mode runs the classical Bayesian engine, and the neural telemetry shown on the page is decorative.
* **DPO / LoRA training loop** — feedback is collected and a fine-tune was trained, but no fine-tuned model is served in production.
* **Cloud Armor and CMEK** — present as deployment templates; not applied to the live project.
* **Manga source-health probe** — the backend can check whether a favourited manga's source still serves it (a real round-trip to Suwayomi, not a cache read), but no page calls it yet; the intended entry point is the work-detail view, outside the Library page.

**Deployment:** the production service is manual-deploy only and the GPU brain image is built separately from the web image, so a backend dependency added for a brain feature does not reach production through the normal web deploy.

---

## 📜 License

Licensed under the [Apache License 2.0](LICENSE).

---

*Developed with ❤️ by the **Animetix Team** - 2026*
