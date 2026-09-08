# 🗺️ Global AI Roadmap (OPERATIONAL)

This document formalizes the strategic planning and technical architecture of semantic, cognitive, immersive, and evolving enhancements for the **Animetix** platform.

---

## 📅 Integration Timeline (Last update: September 7, 2026)

The cognitive and multimodal architecture is broadly built. The project is in a **hardening, cost-control and honesty phase**: much of the work since July has been discovering that features believed shipped were not actually reaching users, and closing that gap.

> **Reading rule for this document.** An entry marked *completed* means the code exists and is merged — **not** that it is deployed or that a user can reach it. Production is manual-deploy only, and the deploy workflow builds only the web image. For what a user can actually do today, read the *Project Status* section of the [README](../README.md), which is maintained against the running system.

```mermaid
gantt
    title Animetix Development Timeline 2026
    dateFormat  YYYY-MM-DD

    section AI Foundations
    Phase A: Research & RAG                  :done, a1, 2026-06-01, 2026-06-05
    Phase B: Inference & Speed               :done, b1, 2026-06-05, 2026-06-10
    Phase C: Learning & DPO                  :done, c1, 2026-06-10, 2026-06-12
    Phase D: Multimodal Immersion            :done, d1, 2026-06-12, 2026-06-13

    section Convergence & Cloud
    Phase M: Berrix Economy                  :done, m1, 2026-06-13, 2026-06-14
    Cloud Integration (GCIP, Cloud Run)      :done, c2, 2026-06-10, 2026-06-15

    section Robustness & Security
    Phase S: Hardening & MLOps               :done, s1, 2026-06-14, 2026-07-07
    Debt Paydown (namespace, god-files, DI)  :done, s3, 2026-07-05, 2026-07-10
    Accessibility Audit (WCAG)               :done, s2, 2026-07-07, 2026-08-06

    section Incidents & recovery
    Production outage (billing disabled)     :crit, done, i1, 2026-08-03, 2026-08-15
    GPU cost diagnosis & fixes               :done, i2, 2026-08-11, 2026-08-16
    AdSense refusal & crawler-facing body    :crit, done, i3, 2026-09-06, 2026-09-07

    section Aug-Sep delivery
    Manga multi-source & local mirror        :done, d2, 2026-08-20, 2026-09-01
    Brain/LLM service split                  :done, d3, 2026-08-24, 2026-08-27
    Otaku fine-tune (guards, barrier)        :active, d4, 2026-08-28, 2026-09-15

    section Open
    Ghost Labs stabilization                 :o1, 2026-09-08, 2026-10-01
    Re-measure GPU cost after the split      :o2, 2026-09-08, 2026-09-20
```

---

## 🛠️ Status of Technical Specifications

#### Phases A-D: Core Foundations (COMPLETED)
*   **Hybrid RAG & Graphs:** `HierarchicalGraphRAGService` over Neo4j.
*   **Unified Inference:** Ollama and Gemini via `InferencePort`. *(Corrected: there is no OpenAI path — the OpenAI/Anthropic entries that once appeared in the pricing registry were dead rows and have been removed.)*
*   **DPO Learning:** Autonomous feedback loop for prompt optimization; preference pairs are collected on a schedule.
*   **Vision & 3D:** implemented in the backend. **Not operational for users** — the volumetric viewer is a placeholder and several vision labs error in the browser. See the README's *Project Status*.

#### Phases E-L: Advanced Cognition (COMPLETED - Integrated)
*   **Tree of Thoughts (ToT):** beam search over LLM reasoning branches, one model call per node.
*   **Neuro-Symbolic Profiling:** Z3 solver for preference deduction.
*   **Hebbian Plasticity:** Real-time evolution of user semantic weights.
*   **Multiverse Synthesis:** Autonomous generator of fictional worlds with HITL validation.

#### Phase M & Cloud: Economy & Infrastructure (COMPLETED, then simplified twice)
*   **Berrix Economy:** the platform is 100% free; 31 features are metered in Bx, each anchored to a measured USD compute cost.
*   **Payments removed (2026-07-07):** the entire Stripe stack was deleted — Berrix cannot be bought, and the developer API "pro" tier is granted manually for free.
*   **Rewarded ads removed (2026-07-24):** ad-gated Bx rewards were stripped for AdSense policy reasons. The scaffolding remains but no ad network is wired. **Do not re-enable in production before AdSense is validated.**
*   **Net effect, stated plainly: there is currently no revenue path.** Passive mining (+10 Bx / 3 min) is a pure, capped cost.
*   **SOTA Google Cloud:** GCIP (Auth) and Cloud Run in production. **The production database is Cloud SQL (`animetix-db`), not Neon** — Neon is development-only, and an earlier revision of this document said the opposite. The AlloyDB AI Text-to-SQL surface was removed as dead code (2026-07-05).

#### Phase S: Robustness, Security, MLOps & Billing (COMPLETED in code)
*   **Network Security:** Direct VPC Egress in place. **Cloud Armor WAF rules exist as deployment templates and are *not* applied to the live project** — the previous "configured" wording overstated this.
*   **Embedding & Archetype Drift:** drift checking and alerting (`generate_drift_baselines`), surfaced on the public Transparency Hub.
*   **Explainable AI (XAI):** `XaiDiagnosticService` logprob confidence profiling, attention heatmaps, logit lens projections.
*   **Cost Containment & Webhook**: a billing webhook can shut down GPU services at a budget cap. Note what it does *not* do: it caps the ceiling, it does not stop the service being woken repeatedly — which is what actually produced the August cost incident.

#### August-September 2026 — what was actually delivered
*   **Brain/LLM split (2026-08-26) — written, *not* shipped:** text generation was extracted out of `animetix-brain` into a second GPU service, `animetix-llm`, each image refusing the other's routes via `SERVES_TEXT`. Verified 2026-09-07: the image was never built and the service never deployed, so production still runs one GPU service that does everything. This line previously claimed it as delivered; it belongs under *planned*, not *delivered*.
*   **Manga multi-source:** a catalogue entry can be linked to several sources with exactly one active; source switching preserves read state and drops the page position; chapter counts are fetched without switching.
*   **Local Suwayomi catalog mirror:** extensions, their sources and their icons are mirrored in our own database, so rendering no longer wakes the Suwayomi VM.
*   **Crawler-facing rendering (2026-09-06/07):** the server now fills the SPA root with real prose composed from the page's own i18n keys — 14 pages, ~2 850 words FR / ~2 700 EN. Media detail pages moved to `noindex` and out of the sitemap.
*   **Otaku fine-tune guards:** quarantine repo, evaluation barrier, NaN/Inf check, and a launcher that aborts a diverging run. No fine-tuned model is served.

---

## 📜 Revision Notes

**Global status — corrected.** The previous revision claimed the AI architecture was *"100% stabilized"* and *"the entire cognitive and multimodal architecture is now operational and live"*. That was not true then and is not true now, and the gap between merged code and reachable feature is the single most important thing this project has learned since:

- A twelve-day production outage (2026-08-03 → 08-15) during which `gcloud run services describe` reported `Ready: True` throughout.
- ~$200/month of GPU burned for zero users, driven by health probes and scheduled jobs waking an L4 — while a nightly job that had *never once completed* held the GPU four hours a night.
- A nightly MLOps job OOM-killed before reaching the one step with a user-visible product.
- An AdSense refusal caused by serving an empty `<body>` on 12 154 URLs, which the existing probe reported as green because it only read the `<head>`.

**Method note, earned the hard way:** a manifest describes intent; only the logs describe the bill, and only a request against the live service describes the feature. Verify at the layer the user occupies.

**Immediate priorities:**
- **Re-measure GPU cost** now that there are two L4 services; every figure in [COST_AUDIT.md](COST_AUDIT.md) §2 predates the split.
- **Ghost Labs stabilization**: fix the four `isFormData` upload call sites, then verify each lab against a live backend before rewriting its status.
- **Resolve the nightly MLOps OOM** (regression-benchmark step), or move it out of that job.
- **Give `animetix-data-ingestion` a persistent destination** before ever re-scheduling it.
- Revoke the two dead keys still present in the local `.env` (Tripo3D / Mapbox dashboards).
- Purge the 49 pre-squash migrations once prod has transitioned.
