# 🎭 Animetix: Complete Technical & Functional Reference Guide

This document serves as the comprehensive technical specification and operations manual for the **Animetix** platform (Anime Archetype Engine). It is designed for AI engineers, fullstack developers, and system architects maintaining or extending this cognitive ecosystem.

> ⚠️ **How to read this document (revised 2026-09-07).** Parts of it were written as *design intent* and then read back as description. A pass against the codebase on 2026-09-07 found several named models and algorithms that appear nowhere in the repository, and at least one claim directly contradicted by the running system. Those passages are now marked inline with **`⚠️ Not in the codebase`** or corrected outright, rather than deleted — knowing what was *intended* is useful, as long as nobody mistakes it for what runs.
>
> The authority on what a user can actually reach is the *Project Status* section of the [README](../README.md).

---

## 🏛️ 1. Cognitive Architecture: Hexagon 2.0

Animetix is built around an **Atomic & Hexagonal Architecture** (Ports & Adapters), separating pure business workflows from underlying frameworks.

### A. Core Domain (Pure Intelligence)
The domain layer (`backend/core/domain/`) encapsulates the application's core intelligence:
- **Services (e.g., `AgenticRAGService`):** Orchestrate multi-step cognitive agents.
- **InferencePort:** Interface boundary supporting Server-Sent Events (SSE) streaming, Test-Time Compute (TTC) routing, and `rerank_documents` Cross-Encoder operations.
- **PersistencePort (UnifiedRepository):** Defines unified data read/write rules, delegating to vector search indices and Neo4j relational structures.

### B. Infrastructure (Adapters)
- **Persistence:** Concrete adapters implementing database interfaces (Vertex AI, pgvector, Neo4j, Django DB).
- **Inference:** Implementations for cloud services (Google GenAI, BrainAPI) and local endpoints (Ollama, local Transformers). Uses lazy imports to prevent overhead at startup.
- **Wiring:** Every collaborator is declared in the `dependency_injector` containers and **constructor-injected** into views and services (`@inject` + `Provide[...]`); tests substitute dependencies through provider overrides rather than patching module globals.

---

## 🧠 2. Deep Dive: AI Pipelines & Models

### A. Inference & Reasoning Cascade (LLM & SLM)

> ⚠️ **This four-tier cascade is design intent, not the deployed system (verified 2026-09-07).** What production actually serves is **two** tags, both baked into `Dockerfile.llm` and declared once in [`core/utils/local_models.py`](../backend/core/utils/local_models.py):
> - **`qwen3.8:27b`** — all text generation.
> - **`qwen2.5:1.5b-instruct`** — moderation only, wired as a *separate* adapter singleton so the guardrail never occupies the 27B.
>
> Of the models named below, **`Phi-4-mini` and BitNet appear nowhere in the repository**; there is no ternary-weight quantization path and no "Complexity Analyzer" routing between thinking and synthesis tiers. Keep the section as a statement of where the design was heading, and do not cite it as a description of what runs.

1.  **Thinking Model (8B+ - e.g., DeepSeek-R1 Distill):** *Intended:* triggered only when a Complexity Analyzer detects highly ambiguous queries, generating internal thought steps before outputting text.
2.  **Synthesis Model:** the standard model for conversational output. *This is the one tier that exists* — currently `qwen3.8:27b`.
3.  **Scout & Critic (1B-3B):** ultra-lightweight models for structural sub-second tasks (entity extraction, safety audits, rating). *Partially real*: the 1.5B moderator plays this role for safety; the rest is not wired.
4.  **BitNet Quantization (1.58-bit):** ⚠️ **Not in the codebase.** The quantization actually used is 4-bit (`bitsandbytes`) on the training path.

> **A quantization trap worth carrying out of this section**, because it cost ~25 h of GPU: a repacked 4-bit base can declare `bnb_4bit_compute_dtype: float16` while the training recipe runs in **bf16**. The quantized matmuls then overflow at 65504 with **no `GradScaler`** — that is an fp16 mechanism, and `bf16=True` does not enable it. The run produces NaN silently. Check the *checkpoint's own config*, not the model's name.

### B. Matryoshka Representation Learning (MRL)
Animetix implements MRL on top of the **Jina-v3** embedding model:
- **Concept:** Embedding vectors are trained to pack the most critical semantic information into the early dimensions.
- **Query Flow:**
    1.  **Short-List Phase:** Vector similarity search is executed on the first **128 dimensions** (using an HNSW index). This is up to 8x faster than loading the entire vector.
    2.  **Zoom Phase:** The top 50 matches are re-evaluated using the full **1024 dimensions** for precise ranking.
- **Result:** Semantic search latency is kept below `50ms` on large catalogs.

### C. Multimodal & Audio Pipelines
1.  **Vision encoders — two, for two different jobs.** `google/siglip2-so400m-patch14-384` is used by the **ingestion** pipeline (`vectorize_anime.py`, vision phase). **Live image search runs on `clip-ViT-B-32`**, pinned by SHA rather than HEAD, because an index built with one model cannot be queried with another. Naming only SigLIP here, as an earlier revision did, hides the model that actually answers a user's cover upload.
2.  **Visual Reranker (Qwen-VL):** For complex visual queries, a Vision-Language Model inspects image files directly to confirm similarity.
3.  **Voice Cloning (XTTS-v2, not RVC):** the audio mixin loads **XTTS**; `voice_cloning_service.py` still carries the comment *"In a real RVC implementation…"*, which is the tell — the RVC label describes an intended pipeline, the code runs XTTS. Note also that the **Voice Lab errors in the browser** today (see the README's *Project Status*), so this path is reachable from backend callers only.
4.  **Gemini Multimodal Live API:** Relays PCM audio bidirectionally over WebSockets, bypassing text transcription for low-latency voice-to-voice companion dialogues.

---

## 🕸️ 3. Knowledge Graph & GraphRAG

### A. Neo4j Ontology
The graph database maps structural relationships:
- **Nodes:** `Media`, `Studio`, `Creator`, `Character`, `MicroTag` (granular themes).
- **Edges:** `PRODUCED_BY`, `CREATED_BY`, `FEATURES`, `HAS_THEME`, `INFLUENCED_BY`.

### B. Graph Algorithms
- **Multi-Hop Traversal:** The agent can navigate relationships (e.g., *"Find anime produced by the studio that made 'Arcane' but with an art style resembling 'Spirited Away'"*) by traversing graph nodes before performing vector similarity matches.
- **Louvain Community Summarization:** Runs community detection on the works projection to summarize global knowledge clusters (e.g., "History of Cyberpunk in the 90s"), with a label-grouping fallback so a map is always produced. *(The algorithm is **Louvain** — `graph_community_partitioner.py`. Earlier revisions said Leiden.)*

> **This has never run in production.** The partitioner is invoked only by the nightly MLOps job, which was OOM-killed before reaching it on every night of a 30-day log window; `/graph/map/` only reads the cache that job fills. The generator was moved to step 0 so it completes before the kill — but note the consequence, because it is counter-intuitive: **the OOM was accidentally protecting the GPU budget.** Partitioning chains one LLM call per community, so fixing the ordering *introduces* a nightly GPU cost that never existed. Measure it on the first deployment rather than discovering it on the invoice.

---

## 🎮 4. Game Modes In-Depth

### 1. Paradox Quest (Neuro-Symbolic Logic)
*   **Engine:** Fuses LLMs with a formal logic solver (Z3).
*   **Workflow:**
    1.  **Fact Extraction:** The LLM extracts narrative properties of titles as Boolean states.
    2.  **SAT Solver:** The **Z3 Solver** processes these predicates to mathematically prove which item is the intruder.
    3.  **Narrative Rendering:** The LLM translates the logical contradiction into a riddle.

### 2. Akinetix RL (Reinforcement Learning)
*   **Engine:** ⚠️ **No trained policy exists or is served.** `AkinetixRLService` initialises with `_model = None` and `_is_ready = False`; a PPO training script exists (`backend/scripts/train_akinetix_rl.py`) but has never produced a served policy.
*   **What actually runs:** the mode is an **alternate front-end over the classical Bayesian guessing engine**, themed as an agent narrowing its candidate set. The neural telemetry displayed on the page is decorative.
*   **Intended workflow (unbuilt):** train an agent in the simulated Gym environment to select questions maximizing information gain, guessing in minimal turns. *Note that the classical Akinetix engine already computes exact closed-form EIG — so the RL variant would have to beat an optimal-per-turn baseline, which is worth deciding before spending on it.*

### 3. The Forge (Multimedia Generation)
*   **Engine:** Stable Diffusion XL + IP-Adapter + ControlNet.
*   **Workflow:** Fuses two creative IPs. The LLM generates a hybrid synopsis, while the diffusion pipeline generates posters preserving character features and postures.

### 4. Spatial Computing (3D Reconstruction)
*   **Engine:** DepthAnything + Three.js renderer.
*   **Workflow:** Estimates depth maps from 2D posters and generates a 3D volumetric scene.
*   ⚠️ **Not reachable from the browser.** The Spatial Lab's uploads fail (see below), and the volumetric reconstruction viewer is a placeholder. A measured cause for the upload failure: `SpatialLabPage` posts `FormData` without the client's `isFormData` flag, so the request is sent as `application/json`, the browser cannot add the multipart boundary, and Django receives an empty file — a systematic 400. The same one-word defect affects `VideoLabPage`, `SoundscapeLabPage` and `MangaVoicePage`.

---

## 📊 5. MLOps, Security & Observability

### A. Critic (Ragas)
Animetix employs an **LLM-as-a-Judge** evaluation loop on Ragas metrics (Faithfulness, Relevancy), through `ragas_eval_service`, the `run_rag_ablation` command and the nightly pipeline.

> ⚠️ **"Every generation is audited" overstates it.** Ragas runs in the **offline evaluation and ablation tooling** and in the scheduled pipeline — not as a synchronous gate on each user-facing generation. The Expert Nexus pipeline does carry its own judge step that rates faithfulness before an answer is finalized; that is the one live path, and it is not Ragas.
>
> Also note: `ragas` is imported by code but **declared in no requirements file**, alongside `unsloth`. Both belong to the one-shot GPU scripts. That is deliberate, but it means a fresh environment will not have them.

### B. DPO Pipeline (Direct Preference Optimization)
- **Ingestion:** User upvotes/downvotes and corrections are captured.
- **Feedback Loop:** Malformed generations are formatted into `(Prompt, Chosen, Rejected)` JSONL datasets.
- **Alignment:** Datasets are used for continuous LoRA training.

### C. Explainable AI (XAI) & Latent Space Projection
- **Token logprobs & Uncertainty**: Inspects token-level logprobabilities and cumulative entropy directly during streaming generation to measure confidence and flag hallucination risks.
- **Attention Heatmaps & Logit Lens**: Collects attention matrices and projects intermediate representation vectors onto the vocabulary space (logit lens) to visualize which layers formulate specific reasoning concepts.
- **Neural Diagnostics**: Exposes an interactive visualizer mapping the user's current query alongside catalog embeddings inside a projected 3D semantic space.

### D. Embeddings & Archetype Drift Detection
- **Baselines & Distributions**: Scheduled batch jobs calculate Wasserstein distance / semantic drift of recent user query embeddings against baseline distributions (`generate_drift_baselines`).
- **Alerting**: Automatically triggers alerts and recalibrates user semantic weights if an archetype collapse (e.g., preference saturation or drift) is detected.

---

## 🛡️ 6. Safety, Compliance & Billing Automation

- **Prompt Sanitization**: Ingested context is audited to block indirect prompt injections.
- **Token DoS Protection**: Rate limiting and payload size gates protect endpoints.
- **OpenTelemetry Tracing**: Spans are enriched with semantic agentic attributes and exported directly to Cloud Trace.
- **Secure Billing Budget Caps**: Relies on a secure Pub/Sub Push Subscription OIDC webhook (`/api/billing/webhook/`) that listens to GCP billing budget alerts.
- **Graceful Degradation**: When a budget cap is reached, the webhook updates the active service state, shutting down the heavy GPU inference services and falling back to lighter engines.

> ⚠️ **"Guarantee 0% cost overrun" is not what this mechanism does, and the difference was expensive.** A budget cap bounds the *ceiling*; it does nothing about the service being woken repeatedly under the cap. Measured over 30 July → 3 August 2026, with essentially no users: **31–35 L4 starts per day**, each billed ~5 min 30 s, plus ~4 h every night — about **210 h/month, ~$200**. The causes were all wake-ups, not inference: `/health` served *by the GPU service itself*, an adapter constructor probing every engine's `health_check()`, an hourly monitor sending a real `POST /generate`, and a nightly job holding the GPU for four hours while completing zero times.
>
> **Method note for the next audit:** do not infer GPU cost from `minInstances`. Count `textPayload:"Starting new instance"` per day and reconstruct instance lifetimes from `labels.instanceId`. A manifest describes intent; only the logs describe the bill.

---

## 🚀 7. Deployment Lifecycle

1.  **Declarative Manifest**: Define environment variables, scaling thresholds, WAF rules, and Secrets references in [deployments.yaml](file:///c:/Users/bahma/PycharmProjects/Projet%20solo/Double_scenario_Project/deploy/deployments.yaml).
2.  **Staging**: Deploy using Docker Stack (Postgres, Redis, Neo4j, Ollama).
3.  **Pre-Flight**: Execute `python backend/api/manage.py check_db_status` and `python scripts/verify/pre_flight_check.py` to validate environment bindings.
4.  **Production**: Enable the ASGI server (Daphne/uvicorn workers) for SSE streaming and WebSockets.
5.  **Ship**: Production deploys are **manual-only** — `gh workflow run ci.yml -f deploy_to_prod=true` builds and rolls out to Cloud Run (`europe-west9`), served publicly at **https://animetix.xyz** through the Cloudflare Worker proxy.

> ⚠️ **That command builds the web image and nothing else.** The two GPU images (`Dockerfile.brain`, `Dockerfile.llm`) and the Suwayomi VM are deployed by separate, manual steps. A dependency added for a brain or LLM feature therefore never reaches production through step 5 — **the workflow goes green while the feature stays dead**. Deploying a derived image is ~5 minutes against ~2 hours for a full rebuild, so there is no good reason to skip it.
>
> **Verify at the layer the user occupies.** `gcloud run services describe` reported `Ready: True` throughout a twelve-day outage; the change that proved the fix had landed was a *message change in the logs*. Likewise `/health` reporting `online` does not mean a model is served — a pinned tag once drifted from the image and returned 404 on every generation. The smoke test now asserts the served tag is **registered**, not merely that an HTTP code came back.

---
*End of Technical Document — Animetix. Last verified against the codebase: 2026-09-07. Sections carrying a ⚠️ mark describe design intent that the code does not implement; they were reconciled in this pass, not rewritten away.*
