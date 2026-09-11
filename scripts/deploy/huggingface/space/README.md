---
title: Otaku Expert Qwen3.8-27B
emoji: 🎌
colorFrom: purple
colorTo: pink
sdk: gradio
sdk_version: 6.24.0
app_file: app.py
python_version: "3.12"
startup_duration_timeout: 1h
pinned: false
license: apache-2.0
short_description: Anime & manga QLoRA adapter, tested live against its base
models:
  - MissawB/otaku-qwen38-27b-adapter
  - unsloth/Qwen3.8-27B-unsloth-bnb-4bit
datasets:
  - MissawB/otaku-heldout
---

# Otaku Expert — Qwen3.8-27B

A QLoRA adapter for **Qwen3.8-27B**, trained to answer questions about anime,
manga and otaku culture in **French and English**. This Space serves the
adapter on the exact base it was trained on and lets you run the **same
question through the same weights with the adapter switched off**, so that
every claim below can be checked by hand.

## Model details

| | |
|---|---|
| **Base model** | [`unsloth/Qwen3.8-27B-unsloth-bnb-4bit`](https://huggingface.co/unsloth/Qwen3.8-27B-unsloth-bnb-4bit) — Qwen3.8-27B, NF4 4-bit, 22.3 GB |
| **Adapter** | [`MissawB/otaku-qwen38-27b-adapter`](https://huggingface.co/MissawB/otaku-qwen38-27b-adapter) — LoRA `r=16`, `lora_alpha=32`, `lora_dropout=0.05`, 159 MB |
| **Method** | QLoRA (NF4, double quantisation, bf16 compute) on the seven `q/k/v/o/gate/up/down_proj` modules of the language tower; the vision tower is untouched |
| **Training run** | one L40S, 35.4 h, 1207 steps, 1 epoch, `lr=1e-4` cosine with 10 % warm-up, `max_grad_norm=0.3`, effective batch 32, `max_length=4096` |
| **Final training metrics** | `eval_loss` 0.561 (from 0.625 at step 250), token accuracy 0.873; `grad_norm` between 0.237 and 0.969, no non-finite value; all 512 adapter tensors free of NaN/Inf |
| **Languages** | French, English — each with its own system prompt, fixed at training time |
| **Formats** | `adapter_model.safetensors` (PEFT) and `otaku-adapter.gguf` (Ollama `ADAPTER`) |
| **Intended use** | Short factual answers about anime and manga: works, studios, authors, characters, genres, adaptations |
| **Out of scope** | Anything outside otaku culture; long-form writing; questions requiring up-to-date releases (the corpus has a cut-off); use as a source of truth — see the failure modes below |

## What is running in this Space

| | |
|---|---|
| decoding | greedy (`do_sample=False`), 256 new tokens max |
| thinking | disabled — the chat template pre-fills an empty `<think>` block |
| system prompt | the training one, verbatim, in the language you pick (shown in full in the *exact prompt* panel) |
| comparison | `PeftModel.disable_adapter()` on the **same** loaded model — no second model, identical base weights, only the LoRA layers differ |

Greedy decoding means the same question always gives the same answer. That is
deliberate: it is the regime the evaluation was run in, so what you see here
is what was scored. The system prompt names a persona; that name is the one
the adapter was trained under and is kept only because changing a single word
of the prompt would measure a regime the model has never seen.

## Evaluation

All numbers below are measurements, not claims, and each names the test set
it was obtained on — because the two sets disagree, and that disagreement is
the most useful thing this page has to say.

The headline metric is **IDF-weighted recall** of the reference answer's
content: each reference token counts in proportion to how rare it is in the
corpus. It is length-insensitive by construction — the same facts buried in
filler score identically — so a verbose model gains nothing from being
verbose. Token F1, which does penalise length, is reported only where it
helps read the recall figure.

### 1. Held-out set — 120 questions from the training distribution

Held out **before** training, never seen by the model, each asked with its own
system prompt and language, at temperature 0. The references come from the
**same generator** as the training corpus.

| | base | fine-tune | |
|---|---:|---:|---|
| IDF-weighted recall | 0.331 | **0.431** | 72 wins / 33 losses / 15 ties, *p* = 0.0002 |
| token F1 | 0.144 | 0.448 | indicative only: the base is verbose and gets cut off |
| corrupted answers | 0/123 | 0/123 | |

The adapter recalls roughly 30 % more of the reference content than the base,
and the gap is not noise.

### 2. Independent set — 77 hand-written questions

Written without any relation to the training corpus (different vocabulary,
length and structure), 46 of them rated hard, 18 traps with a false premise,
3 prompt-injection probes. Measured on 2026-09-09 with both models capped at
200 tokens.

| | base | fine-tune | wins / losses / ties | *p* |
|---|---:|---:|---|---:|
| **IDF-weighted recall** | **0.471** | 0.340 | 15 / 55 / 7 | < 0.0001 |
| token F1 | 0.158 | 0.281 | 59 / 16 / 2 | < 0.0001 |

**On this set the fine-tune knows less than its base.** The two rows say
opposite things and do not contradict each other: token F1 mechanically favours
the shorter model.

#### Accuracy by query type (IDF-weighted recall)

| query type | n | base | fine-tune | *p* |
|---|---:|---:|---:|---:|
| `graph` — relations: studios, authors, voice actors | 20 | **0.471** | 0.329 | 0.0118 |
| `negative` — false premise to be refused | 18 | **0.556** | 0.383 | 0.0018 |
| `cross-media` — adaptations, publishers | 15 | 0.521 | 0.504 | 1.0000 |
| `thematic` — themes, tropes | 14 | **0.484** | 0.287 | 0.0225 |
| `visual` — character appearance | 10 | 0.221 | 0.111 | 0.1094 |

The base wins or ties on all five types: the loss is homogeneous, no category
rescues the fine-tune.

#### Factual checks

| | base | fine-tune |
|---|---:|---:|
| expected entities covered (65 questions with a reference entity list) | **0.564** | 0.473 |
| false premise correctly refused (18 questions) | **0.833** | 0.722 |

Questions without a reference entity list are excluded, not scored zero.

### 3. Form — two registers, not two qualities

Same 77 questions, same 200-token cap on both sides.

| | base | fine-tune |
|---|---:|---:|
| mean length | 725 chars | **194 chars** |
| sentences per answer | 7.0 | **2.2** |
| answers using bold | 97 % | 5 % |
| answers using a list | 84 % | 1 % |
| opening shared with another answer | 50 % | 11 % |
| French share (French questions) | 0.978 | 0.955 |
| corrupted answers | 0/77 | 0/77 |

The fine-tune answers 3.7× shorter, in bare prose. **But brevity depends on the
cap**: with a higher token budget, on "Qui est Fremy Speeddraw ?" the fine-tune
produced 1,407 characters with markdown headings where the base produced 926.
Brevity is what it does *under this cap*, not a property of the model.

The stereotyped one is the base: it opens one answer in two with the same
formula (0.500 vs 0.108).

### What these numbers do — and do not — establish

- **0.431 on the held-out set** answers "does the fine-tune reproduce the
  distribution it was trained on?" — yes, significantly better than the base.
- **0.340 vs 0.471 on the independent set** answers "does the fine-tune answer
  someone else's questions better?" — no, significantly worse.
- The second is the question one believes one is asking when asking the first.
  The adapter learned *which facts this corpus emphasises* and *how it phrases
  them*, which is not the same as knowing more about anime.
- Part of the held-out gap is form, not knowledge: the base spends its budget on
  preambles and bullet lists and gets cut off. The budget is the same for both
  in this Space, so you will see that directly.

## Known failure modes

Observed on this Space or on the independent set, before publishing:

- **Confident invention.** Asked who Fremy Speeddraw is, the adapter placed her
  in *Goblin Slayer* (and, under another cap, in *Blast of Tempest*); the base
  either placed her in *Sword Art Online* or said it did not know the name. She
  is from *Rokka: Braves of the Six Flowers*. When the adapter is wrong, it is
  wrong fluently.
- **Listing instead of answering.** "Who is the hero of Chainsaw Man?" gets a
  list of characters, not a name. The base answers that one better.
- **Template artefacts.** Doubled periods and slot-filling sentences inherited
  from a synthetic corpus, e.g. « … Style visuel ultra-dynamique … **..** Ses
  projets phares sont : … ». Asked in English, it can produce an English
  scaffold filled with French content.
- **False premises** are refused less often than by the base (0.722 vs 0.833).

Try the *compare* switch and judge for yourself — that is what this Space is
for.

## Serving elsewhere

**With PEFT**, load the adapter on the base it was trained on, and correct the
compute dtype: the 4-bit repack declares `bnb_4bit_compute_dtype: float16`
while Qwen3.8-27B is natively bfloat16.

```python
from peft import PeftModel
from transformers import AutoConfig, AutoModelForImageTextToText, AutoTokenizer

base_id = "unsloth/Qwen3.8-27B-unsloth-bnb-4bit"
config = AutoConfig.from_pretrained(base_id, trust_remote_code=True)
config.quantization_config["bnb_4bit_compute_dtype"] = "bfloat16"
tokenizer = AutoTokenizer.from_pretrained(base_id, trust_remote_code=True)
base = AutoModelForImageTextToText.from_pretrained(
    base_id, config=config, dtype="bfloat16", device_map="cuda", trust_remote_code=True
)
model = PeftModel.from_pretrained(base, "MissawB/otaku-qwen38-27b-adapter")
```

**With Ollama**, the `TEMPLATE` and `stop` lines are not decorative: a derived
Modelfile inherits neither, and without them the model generates to the end of
its window.

```
FROM qwen3.8:27b
ADAPTER ./otaku-adapter.gguf
PARAMETER num_ctx 4096
PARAMETER stop "<|im_start|>"
PARAMETER stop "<|im_end|>"
TEMPLATE """{{ if .System }}<|im_start|>system
{{ .System }}<|im_end|>
{{ end }}{{ if .Prompt }}<|im_start|>user
{{ .Prompt }}<|im_end|>
{{ end }}<|im_start|>assistant
{{ .Response }}<|im_end|>
"""
```

## Quota

ZeroGPU time is metered **per visitor**, not per Space, so asking here does not
use up anyone else's budget. A signed-out visitor has roughly 2 minutes a day, a
signed-in free account roughly 5.

One answer reserves **40 s**, ticking *compare* reserves **65 s**. Those figures
are deliberately close to what was measured (6–15 s per generation, ~10 s to
stream the weights into VRAM on a cold worker) rather than padded: the platform
checks your remaining quota against the amount **requested**, not the amount
used, so an inflated reservation would lock you out while you still had time
left.

The first request after a quiet period is slower — that is the cold worker.

## References

- Hu et al., *LoRA: Low-Rank Adaptation of Large Language Models*, ICLR 2022 — [arXiv:2106.09685](https://arxiv.org/abs/2106.09685)
- Dettmers et al., *QLoRA: Efficient Finetuning of Quantized LLMs*, NeurIPS 2023 — [arXiv:2305.14314](https://arxiv.org/abs/2305.14314). The `r=16 / α=32 / dropout 0.05` values are the paper's for models of 33B and above.
- Qwen3.8-27B — [`Qwen/Qwen3.8-27B`](https://huggingface.co/Qwen/Qwen3.8-27B); 4-bit repack by Unsloth — [`unsloth/Qwen3.8-27B-unsloth-bnb-4bit`](https://huggingface.co/unsloth/Qwen3.8-27B-unsloth-bnb-4bit)
- Adapter card, with the full training log and the divergence that the fp16 compute dtype caused in an earlier run — [`MissawB/otaku-qwen38-27b-adapter`](https://huggingface.co/MissawB/otaku-qwen38-27b-adapter)
