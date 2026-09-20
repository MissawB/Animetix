# How the Animetix AI Engine Works: End-to-End Guide

Welcome to the comprehensive guide to the **Animetix** (Anime Archetype Engine) Artificial Intelligence ecosystem. This document explains the complete data lifecycle and the inner workings of our AI algorithms, from raw ingestion to real-time multimodal user interactions.

👉 **New:** For a detailed analysis of the academic and scientific foundations powering this system, check out our [Research Papers Documentation (RESEARCH_PAPERS.md)](RESEARCH_PAPERS.md).

> ⚠️ **Reconciled against the codebase on 2026-09-07.** This guide was written partly as design intent. Three claims below are corrected inline because they describe machinery that does not exist: the **two-tier thinking/synthesis routing** (Phase 4), the **trained PPO agent** (Phase 5A), and the **BGE reranker** (Phase 3.3). The Mermaid diagram still shows the intended cycle; read it as the design, and the corrected prose as the system. What a user can actually reach is listed in the [README](../README.md)'s *Project Status*.

---

## 🏛️ Cognitive Cycle Overview

Animetix's intelligence does not rely on a single, static Large Language Model (LLM). Instead, it consists of a dynamic **6-phase cognitive cycle** combining ingestion pipelines, hybrid databases, semantic RAG search, logical reasoning solvers, reinforcement learning agents, and continuous MLOps alignment.

```mermaid
flowchart TD
    subgraph Phase 1: Ingestion & Ingestion
        A1[MAL / Jikan Scrapers] & A2[AnimeThemes Scraper] & A3[Gemini / TV Tropes Synthesizers] --> SyncPipeline{Sync Pipeline / ETL}
    end

    subgraph Phase 2: Multi-Layer Structuring
        SyncPipeline --> B1[(SQLite DB)]
        SyncPipeline --> B2[(JSON Reference Files)]
        SyncPipeline --> B3[(Neo4j Knowledge Graph)]
        SyncPipeline --> B4[(Vector Search DB)]
    end

    subgraph Phase 3: Semantic Retrieval (RAG)
        C1[User Query] --> C2[Matryoshka Embedding]
        C2 --> C3[Vector Similarity + Neo4j Multi-Hop]
        C3 --> C4[BGE Cross-Encoder Reranking]
    end

    subgraph Phase 4: Reasoning Agent
        C4 --> D1[Thinking Model DeepSeek-R1]
        D1 --> D2[Internal Thoughts thought]
        D2 --> D3[Synthesis Model Llama-3]
    end

    subgraph Phase 5: Interactive & Multimodal Playgrounds
        D3 --> E2[Paradox Quest - Z3 Solver]
        D3 --> E3[The Forge - SDXL & Voice Cloning]
    end

    subgraph Phase 6: MLOps & Continuous Improvement
        E1 & E2 & E3 --> F1[LLM-as-a-Judge Ragas]
        F1 --> F2[DPO User Feedback Loop]
        F2 --> F3[GraphHealer & Auto-Fine-Tuning]
    end
```

---

## 🔌 Phase 1: Ingestion & Specialized Scraping

A state-of-the-art AI is only as good as its training/retrieval knowledge base. Animetix continuously compiles specialized data from several external services:

1.  **Jikan (MyAnimeList API Wrapper):** Fetches foundational metadata, ratings, community recommendations, and detailed casting/voice actor profiles.
2.  **AnimeThemes:** Compiles opening (OP) and ending (ED) theme song titles, artists, and music video links to capture the audio identity of anime.
3.  **IGDB (Twitch API):** Maps franchises to their official video game adaptations across all consoles.
4.  **Specialized LLM Synthesizers (Gemini):** Extracts narrative tropes (clichés cataloged from TV Tropes), official streaming platforms availability in France, and real-life geolocations in Japan that inspired backgrounds (*Seichijunrei*).

### The Ingestion Pipeline
All scrapers are structured as scheduled ETL tasks. If a scraping job fails or encounters API rate-limits, it triggers automatic retry policies to respect third-party quotas without crashing the ingestion system.

---

## 🗄️ Phase 2: Hybrid Storage (Multi-Layer Data Architecture)

Once ingested, the data is persisted across four complementary storage engines to optimize different query profiles:

*   **Relational Base (PostgreSQL / SQLite):** Manages relational integrity for user sessions, accounts, profile variables, and transactional metadata.
*   **JSON Reference Files (`clean_root_animes/mangas.json`):** Versions the cleaned dataset directly in the repository, acting as a reliable, offline baseline for local fallbacks.
*   **Knowledge Graph (Neo4j):** Models topological relationships. Entities (`Media`, `Studio`, `Creator`, `Character`) are nodes connected by directed, typed edges (`PRODUCED_BY`, `FEATURES`, `INFLUENCED_BY`).
*   **Vector Search DB (pgvector, optional Vertex AI):** Stores high-dimensional mathematical embeddings of plots and tropes to execute sub-second semantic lookups.

---

## 🔍 Phase 3: Semantic Retrieval (RAG - Retrieval Augmented Generation)

When a user submits a query (e.g., *"Find a cyberpunk manga from the 90s about human memories"*), Animetix avoids rigid keyword matching. It feeds the query through a modular RAG pipeline:

### 1. Matryoshka Representation Learning (MRL)
The query is vectorized using the **Jina-v3** embedding model, which is optimized with Matryoshka representation learning:
- A "rough" similarity lookup is executed in less than `10ms` on the first **128 dimensions** of the vector (indexing via HNSW).
- The top 50 candidates are then re-scored using the full **1024-dimensional** vector for maximum accuracy.

### 2. Multi-Hop Graph Traversal
Simultaneously, the query context is matched against Neo4j. If a user references a studio, a director, or a specific franchise character, Neo4j traverses relationships to extract connected creators, studio history, and character details.

### 3. Cross-Encoder Reranking
Candidates retrieved from both the vector index and the knowledge graph are unified and sent to a cross-encoder. Unlike bi-encoder embeddings that encode queries and documents independently, the Cross-Encoder processes the query-document pair jointly. It outputs an absolute relevance score, filtering out unrelated documents to prevent LLM hallucinations.

> ⚠️ **Correction:** the model is **`cross-encoder/ms-marco-MiniLM-L-12-v2`** (`RERANKER_MODEL` in `core/utils/local_models.py`, revision pinned in the model registry), not a BGE reranker. Note also that the live **text-RAG path ranks with TF-IDF** (`rag/hybrid_index.py`); the cross-encoder is available and is used by the offline ablation tooling. Do not read this section as describing every retrieval a user triggers.

---

## 🧠 Phase 4: Reasoning Agent (LLM & Test-Time Compute)

The compiled context, system instructions, and user query are assembled into a prompt and routed based on complexity:

### Complexity Analyzer & Test-Time Compute (TTC)

> ⚠️ **This routing is not implemented.** There is no complexity analyzer choosing between a "simple" and a "deep reasoning" model. **One text model is served** — `qwen3.8:27b` — plus a `qwen2.5:1.5b-instruct` moderator on a separate adapter, both baked into `Dockerfile.llm`. `Phi-4-mini` and BitNet, named elsewhere in the docs as part of this cascade, appear nowhere in the repository.
>
> Multi-step reasoning does exist, but as **explicit pipelines rather than model routing**: the Tree-of-Thoughts lab expands and prunes a beam one model call per node, the CoVe Oracle drafts → self-questions → verifies → revises, and the Expert Nexus runs router → processors → synthesizer → judge. Those are real; the tiered-model story is not.

*Intended design, kept for reference:* a lightweight model analyzes the prompt's ambiguity — simple queries routed to a fast synthesis model, complex ones to a deep reasoning model emitting `<thought>...</thought>` steps before the final text.

---

## 🎮 Phase 5: Interactive Game Suite Engines

Animetix's domain services orchestrate multiple advanced game engines:

### A. Akinetix (and the "RL" variant)
Akinetix attempts to guess the character or work the user has in mind.
- **What runs:** an exact, closed-form **expected information gain** computation. Every attribute in the pool is scored each turn, and the engine asks within a variety band of the best question — this is the real, deployed algorithm, and it is optimal per turn.
- **The question pool is bounded by a lexicon, not by the catalogue.** Since 2026-08-27 an attribute with no entry in `lexicon.py` is never asked. Adding a new tag source without also translating it changes nothing the player sees.
- **The "Akinetix RL" mode was removed on 2026-09-20.** What lived behind it was a training simulator with no learned policy (`_model = None`), whose `process_answer` never narrowed the candidate pool and guessed the first catalogue entry; the page now redirects to Akinetix, which already computes exact per-turn information gain.

### B. Paradox Quest (Neuro-Symbolic Logic)
The user must identify a thematic "intruder" among three titles.
- **Neural Layer:** An LLM extracts Boolean properties and narrative facts from each title.
- **Symbolic Layer:** These facts are compiled into logic predicates and solved via the **Z3 Theorem Prover** (SAT solver). Z3 mathematically proves which title violates the logical properties and constitutes the intruder.
- The LLM then translates the cold logical proof back into a playful riddle.

### C. The Forge (Creative Multimedia Fusion)
Allows users to merge two media styles (e.g., *Dragon Ball* drawn in the art style of *Studio Ghibli*).
- Uses **Stable Diffusion XL** along with **IP-Adapter** (to maintain character features) and **ControlNet** (to guide posture and frame composition).
- Runs **XTTS-v2** to clone the voice of the characters for interactive zero-shot speech.

---

## 📊 Phase 6: MLOps & Continuous Evaluation Loop

The platform self-evaluates and aligns dynamically in production:

1.  **LLM-as-a-Judge (Ragas):** A critic agent audits responses against Ragas metrics:
    - **Faithfulness:** Is the response strictly backed by the RAG context? (Anti-hallucination guard).
    - **Answer Relevancy:** Does the output directly answer the user's intent?
    If the scores fall below a strict threshold (e.g., 0.7), the response is corrected before delivery. *(Scope note: Ragas runs in the offline ablation tooling and the scheduled pipeline. The one live judge is the Expert Nexus's own faithfulness rating step — not Ragas on every generation.)*
2.  **DPO Preference Ingestion:** User feedback (upvotes/downvotes) and text corrections are captured. Failures are stored in `(Prompt, Chosen, Rejected)` JSONL datasets. Sensor jobs aggregate them every 10 minutes.
3.  **Continuous Fine-Tuning:** ⚠️ **Not continuous, and nothing fine-tuned is served.** The dataset is clean and published, the QLoRA recipe exists, and the path is guarded end to end — checkpoints land in a **quarantine** repo, the canonical repo waits for an explicit GO from an evaluation barrier, and a NaN/Inf check refuses a corrupt adapter before it can reach anyone. Those guards were not precautionary theatre: the last full run **diverged silently for 887 steps**, ~25 h and ~$45, and the sanity check only ran *after* training. The launcher now aborts a diverging run instead of paying for all of it.
4.  **Autonomous GraphHealer:** A background service monitors the Neo4j graph to detect isolated nodes, dead edges, or lore contradictions, automatically writing Cypher queries to repair and enrich the knowledge graph.

> **A caution that applies to this whole phase.** These loops live in the nightly MLOps job, which has been **OOM-killed before finishing on every night of a 30-day log window**. Each of its eight steps sits in its own `try/except`, which creates the impression that no step can block the next — false for a SIGKILL, which nothing catches. **Step order is the only real protection.** Two of the steps cannot succeed at all in that container: a regression benchmark that exhausts 4 GiB, and a `train_expert_model` call attempting a fine-tune with no GPU.
