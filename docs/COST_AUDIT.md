# 📊 Cost Audit & Economic Strategy - Animetix

This document presents a detailed audit of the operational costs for the **Animetix** platform and defines the sustainability of the economic model based on **Bx** (Berrix tokens).

---

## 1. Artificial Intelligence & Inference (Variable Costs)

Animetix uses a hybrid inference architecture to balance "SOTA" performance and cost-effectiveness. Costs are calculated by the internal `PricingService`.

### 1.1. Large Language Models (LLM)
*Average cost per 1 million tokens (Input + Output).*

| AI Engine | Usage | Cost (USD/1M tokens) |
| :--- | :--- | :--- |
| **Gemini 3.5 Flash** (`google_genai`) | Complex RAG, VN scenarios, S2S Live | **Flash tier (~$0.15 to $0.60, est.)** |
| **`animetix-llm` (self-hosted)** | All text generation + moderation | **$0.00 per token** — the cost is L4 wall-clock, see §2 |
| **`animetix-brain` (self-hosted)** | Vision only: CLIP/CCIP, image, video, audio, 3D, manga OCR | **$0.00 per token** — same, L4 wall-clock |
| **Local LLM (Ollama)** | Development only | **$0.00** (developer machine) |

> ✅ **Audit note (2026-07-17) — RESOLVED, verified 2026-09-07.** The note read: *"`PricingService` carries dead `gpt-4o`/`gpt-3.5-turbo`/`claude-3-sonnet` rows and has no `gemini-*` entry, so live Gemini calls fall through to the `0.0` unknown-engine fallback and register as free."* Both halves are fixed: [`pricing_service.py`](../backend/core/domain/services/pricing_service.py) now imports `GEMINI_FLASH` / `GEMINI_LIVE` / `GEMINI_EMBEDDING`, and **no OpenAI or Anthropic identifier remains** in the file.

> ⚠️ **The served model changed and this table lagged it.** There is no "Qwen3.5 4B/8B" tier: since the August 2026 split, the single served text tag is **`qwen3.8:27b`** with a **`qwen2.5:1.5b-instruct`** moderator, both baked into `Dockerfile.llm`, with one source of truth in `core/utils/local_models.py`. Self-hosted inference has **no per-token price at all** — billing it that way is the mistake this document made. What it costs is L4 *time*, which §2 measures.

### 1.2. Generative Models (Per-unit)
*Cost per single request.*

| Model | Action | Cost (USD/unit) |
| :--- | :--- | :--- |
| **FLUX.1-schnell** | Image Generation (Forge) | **$0.03** |
| **SDXL Turbo** (legacy) | Image Generation (fast) | **$0.01** |
| **Coqui XTTS-v2** | Voice Cloning + S2S TTS | **$0.005** |
| **Manga OCR** | Text Extraction | **$0.00** (Local execution) |

---

## 2. Infrastructure & Cloud (Fixed Costs)

Estimation based on a production deployment on **Google Cloud Platform (GCP)** or a specialized GPU provider (RunPod/Lambda).

| Resource | Service | Est. Monthly Cost | Role |
| :--- | :--- | :--- | :--- |
| **GPU vision (`animetix-brain`)** | Cloud Run GPU (serverless, L4) | ~~**$0 idle**~~ → ~~210 h/mois~~ → **9 h/mois mesure le 2026-09-10**, puis **~1 h 20/mois (18 min x 4,3 semaines)** apres passage de `maintenance-mlops` en hebdomadaire (voir les deux corrections ci-dessous) | CLIP/CCIP, image, video, audio, 3D, manga OCR |
| **GPU text (`animetix-llm`)** | Cloud Run GPU — **jamais deploye** : aucun service `animetix-llm` n'existe (verifie 2026-09-10) | **€0** | `LLM_API_URL` pointe sur le L4 du brain |
| **Cloud Run** | Django Backend | **~€3 mesure** (2026-09-10) | API, WebSockets, scheduled Jobs |
| **Base de production** | **Neon** `frosty-cloud-93307388` (eu-central-1, Launch) depuis le 2026-09-10 | **~2 € estimé**, à confirmer sur la 1re facture | Persistance relationnelle **et** magasin de vecteurs |
| ~~Cloud SQL~~ | `animetix-db` **supprimée le 2026-09-11** (fenêtre d'observation ramenée à 1 jour, Neon sans erreur et déjà 2 migrations en avance). Plus de retour arrière ; seul le dump d'avant-bascule reste dans `gs://animetix-build-bucket/migration/` | **0 €** | — |
| **Neo4j Aura** | Managed graph | **€0 — l'instance n'existe plus** (DNS ne resout pas, 2026-09-10) | Knowledge graph |
| **Redis** | Upstash serverless (Memorystore supprime le 2026-07-22) | **~€0** | Channels layer, caching |
| **Compute Engine** | `animetix-suwayomi` (e2-medium, sleeps by default) | low, usage-driven | Manga sources backend |
| **Cloud Storage** | GCS Buckets | **~€0,30 mesure** (11,5 Go au total, 2026-09-10) | Media assets, manga pages, deploy assets |
| **Artifact Registry** | `animetix-repo` (europe-west9) | **12–24 € — poste n°1 avant la purge du 2026-09-10** | Images web + brain (modeles bakes) |
| **Persistent Disk** | 2 disques `animetix-suwayomi` (40 Go, VM eteinte) | **~€2,5** | Bibliothèque manga, conservée à dessein |

> ⚠️ **This table previously double-counted the vector store** as a separate $30–60 line. pgvector is an **extension inside the same Cloud SQL instance** — it has no bill of its own. It also listed "Celery Workers", which no longer exist: scheduled work runs as **Cloud Run Jobs** driven by Cloud Scheduler.

> ⚠️ **A second L4 service is now in the picture and is not in the numbers below.** The 2026-08-11 measurement was taken when there was **one** GPU service. The text extraction (2026-08-26) created `animetix-llm`, which is woken by a different set of callers than the brain. **Re-measure before quoting any GPU total** — the method is at the end of the correction note.

**Total mesure (2026-09-10) : ~33–45 €/mois avant intervention, ~13–16 €/mois apres — et ~9 €/mois depuis la suppression de Cloud SQL le 2026-09-11.** Le GPU n'est plus le poste dominant : il est tombe de ~210 h/mois a **9 h/mois** (une reprise par jour, 18 min), puis a **~1 h 20/mois (18 min x 4,3 semaines)** en passant `maintenance-mlops` en hebdomadaire. Le poste n°1 etait devenu le **stockage d'images**, absent de ce tableau jusqu'ici.

> ⚠️ **Audit note (2026-06-22): GPU cost posture corrected — the brain already scales to zero.**
> The `animetix-brain` GPU service runs on **Cloud Run (serverless)**, deployed by the versioned script [`scripts/deploy/gcp/deploy_brain.py`](../scripts/deploy/gcp/deploy_brain.py) (NVIDIA L4, secrets, VPC egress, GCS-FUSE model volume). Cloud Run's default `minInstances=0` means the GPU **already scales to zero → $0 when idle** (cold-start latency on the first request); the earlier "$450-1200 fixed" framing was inaccurate — this cost is load-driven, not a permanent floor.
> The residual gap was that the scaling bounds were *implicit*: `--min-instances`/`--max-instances` were unset, so scale-to-zero was undocumented and `max` defaulted to 100 (uncapped). **Fixed 2026-06-22** by making `--min-instances=0` and `--max-instances=3` explicit in the deploy script (the ceiling is aligned with the `restore_brain_service` default). The GPU cost floor is now auditable from git.

> 🛑 **Correction (2026-08-11): "$0 when idle" was true of the configuration and false in fact — the GPU was never left idle.**
> Measured on Cloud Run logs (30 July → 3 August, a period with essentially no users): **31–35 L4 instance starts per day**, each billed **~5 min 30 s** (5 sampled instance lifetimes, 5m23→5m36), **plus ~4 h straight every night** — about **7 h/day, ~210 h/month**. `minInstances=0` was never the binding constraint; what mattered was **who kept waking the service**:
> - `/health` is served **by the GPU service itself**, so every liveness probe cold-starts an L4 and loads two Ollama models onto the GPU;
> - `FallbackInferenceAdapter.__init__` probed **every** adapter's `health_check()`, so any scheduled job woke the GPU without running a single inference;
> - the hourly monitor sent a real `POST /generate` ("ping") — 24 wake-ups/day, ~2.2 h of L4 for a liveness test;
> - `cpu-throttling: false` means instance-based billing, so the idle minutes after each probe are billed in full (4 vCPU + 16 GiB + L4);
> - the nightly ingestion job held the GPU 4 h/night **producing nothing** (it crashed on every save and was retried 4×).
>
> Fixed in `2bcda453`, `f96d0590`, `c72e3eeb`, `e8f02555` — none of it deployed yet (see TODO.md 🟠). **Method note for whoever audits this next: do not infer GPU cost from `minInstances`.** Count `textPayload:"Starting new instance"` per day and reconstruct instance lifetimes from `labels.instanceId` (first and last log). A manifest describes intent; only the logs describe the bill.


> 🛑 **Correction (2026-09-10) : le poste n°1 n'etait plus le GPU mais le registre d'images — et il ne figurait pas dans ce tableau.**
> Inventaire live `gcloud`, projet `animetix` :
> - **Artifact Registry : 245 Go, 42 images, 2 servies.** Les images `brain` embarquent les modeles (~13 Go piece) et il y en avait 16. **37 images non referencees supprimees le 2026-09-10** ; conservees : `brain@240952ad` (servie), `web@732ba9af` (servie, tag `latest`), `web@32ab3049` (retour arriere). Attention : la taille facturee ne baisse qu'apres le ramasse-miettes d'AR, pas immediatement apres le `delete`.
> - **Une politique de nettoyage existait deja mais en `dryRun: true`** — elle n'a jamais rien supprime. Telle qu'ecrite (`olderThan: 30d`, `tagState: ANY`, **aucune regle `keep`**), l'armer en l'etat aurait supprime l'image brain servie une fois celle-ci agee de 30 jours. Toute reecriture doit commencer par une regle `Keep` / `mostRecentVersions`.
> - **Le GPU ne se reveille plus qu'une fois par jour, 18 min** (03:01→03:19 UTC), depuis la suppression du job `data-ingestion` le 2026-09-07. Le seul declencheur restant etait `maintenance-mlops`, **passe en hebdomadaire le 2026-09-10** (`0 5 * * 1`, Europe/Paris).
> - **6 des 7 etapes de `maintenance-mlops` sont des no-ops**, chronometrees dans les logs : la carte du monde interroge un Neo4j dont le DNS ne resout plus et sert 7 communautes factices codees en dur ; le *graph healer* enchaine 100 resolutions DNS echouees ; pre-entrainement, RAGAS et sync latente durent moins d'une seconde chacun. Seule l'etape « AI regression benchmarks » travaille (7 min) — c'est elle qui allume le L4.
> - **PITR desactive sur `animetix-db`** le 2026-09-10 (sauvegardes quotidiennes conservees, 7 retenues). Instance restee `RUNNABLE`, sans coupure observee.
> - **Cloud Logging n'est pas un poste** : ~5 000 entrees sur 7 jours, tres loin des 50 Gio gratuits.
> - Restent non mesurables en CLI : Sentry (`SENTRY_DSN` cable) et les appels Gemini (`GEMINI_API_KEY`), factures hors GCP.


---

## 3. Third-Party Services & Observability

| Service | Monthly Cost | Role |
| :--- | :--- | :--- |
| **Firebase Auth** | Free (standard tier) | Authentication & Security |
| **Sentry / PostHog** | **$50 - $100** | Error monitoring and Product Analytics |

> ⚠️ **The Stripe row was removed (verified 2026-09-07).** The payment stack was deleted on 2026-07-07; `developer.py` now grants the Pro tier manually and for free, and there is no Bx pack endpoint. Only a secret-scrubbing regex still mentions Stripe.

---

## 4. Profitability Analysis: The "Berrix" Model (Minimal Margin)

> 🛑 **Read this before the rest of the section (2026-09-07). Both revenue streams modelled below are switched off.**
> - **Rewarded ads**: the code exists (`ad_reward_bx()`, a verifier), but **no ad network is wired** — `REWARDED_ADS_PROVIDER` is unset and the verifier stays in stub mode. Ad-gated Bx rewards were **removed in July 2026 for AdSense policy reasons**, and must not be re-enabled in production before AdSense itself is validated.
> - **Direct purchase**: removed entirely on 2026-07-07 with the Stripe stack. There is no pack catalogue and no purchase endpoint.
>
> What remains is **passive mining at +10 Bx per 3 minutes** — an explicit, capped loss-leader financed by nothing. So §4.1 and §4.2 describe an *intended* model, not the running one, and the correct current statement is: **every Bx spent is a pure cost.** They are kept because the calibration is still the reference if either stream is ever switched back on.

> **Margin model (2026-06-23): guaranteed by construction.** All Bx economics
> derive from one source of truth, `backend/core/domain/services/berrix_economy.py`:
> a net Bx value (`BX_PRICE_USD_NET ≈ $0.00043`) and a configurable
> `TARGET_MARGIN` (default 10%). Feature prices (`FEATURE_BX_COSTS`) are held at
> or above `bx_cost_for_usd()` — a floor test enforces it. Rewarded ads grant
> `ad_reward_bx()` (≈ 41 Bx, down from 250) so ad-funded Bx keep the margin;
> passive mining (10 Bx) is an explicit, capped loss-leader. Packs are sold from
> a server-authoritative catalog at the canonical rate.

The **Berrix** (Bx) token system was recalibrated on June 13, 2026, to shift from a profitable model to a **"Break-even" (Social Equilibrium)** model, minimizing margins for the user's benefit.

### 4.1. Cost/Revenue Ratio (Advertising)
*   **Average revenue of a Rewarded Ad (30s):** ~$0.015 to $0.025.
*   **User Credit:** **+~41 Bx** (calibrated for 10% margin).
*   **Cost of a standard AI call (5 Bx):** ~$0.00005.
*   **Cost of a Forge Image (50 Bx):** ~$0.0005.

**Observation:** A single video ad now finances approximately 400 to 500 simple AI calls or 5 creative fusions. The generated surplus is used to cover the GPU service usage — which, on serverless Cloud Run GPU, is a *variable* load-driven cost, not a permanent fixed cluster (see §2 audit note).

### 4.2. Cost/Revenue Ratio (Direct Purchase)
*   **Initiate Pack (10,000 Bx for €4.99):**
    *   Net revenue (after Stripe/Apple fees): ~$4.30.
    *   Max service cost (if entirely spent on images): ~$1.00.
    *   **Gross Margin: ~75%** (Reinvested in fixed infrastructure costs).

---

## 5. Recommendations for Optimization

1.  **Stop paying for wake-ups, not for tokens.** The measured bill was driven almost entirely by *who woke the L4*, not by inference volume. Before any other optimisation, audit the callers (health probes, scheduled jobs, adapter constructors) — this is where ~$200/month went with zero users.
2.  **Re-measure with two GPU services.** Every figure in §2 predates `animetix-llm`. Counting only `animetix-brain` now under-reports the GPU bill by an unknown amount.
3.  **Semantic Caching:** Implement a semantic cache for RAG to avoid paying twice for identical queries from different users.
4.  **Image Compression:** Use WebP aggressively to reduce bandwidth egress and GCS storage costs.

> Two recommendations were dropped as obsolete: *"migrate chat to SLMs like Qwen3.5-4B on our own instances"* (done — all text is self-hosted on `animetix-llm`, so there is nothing left to migrate), and *"use Spot instances for Celery workers"* (there are no Celery workers, and Cloud Run does not offer Spot).

---
*Last audit update: September 7, 2026 — §1.1 realigned on the served model (`qwen3.8:27b`) and the brain/LLM split; the 2026-07-17 PricingService gap verified closed; §2 corrected for the second L4 service, the double-counted vector store and the non-existent Celery workers; Stripe row removed; §4 flagged as describing switched-off revenue streams. The GPU measurement in §2 still predates the split and needs re-taking.*
