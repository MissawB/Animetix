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
short_description: Test the otaku QLoRA adapter against the base it beats
models:
  - MissawB/otaku-qwen38-27b-adapter
  - unsloth/Qwen3.8-27B-unsloth-bnb-4bit
datasets:
  - MissawB/otaku-heldout
---

# Otaku expert — Qwen3.8-27B

Ask an anime/manga question, in French or English, to a QLoRA adapter trained on
otaku culture — and, if you tick the box, watch the **same base model answer the
same question without the adapter**.

## What is actually running

| | |
|---|---|
| base | [`unsloth/Qwen3.8-27B-unsloth-bnb-4bit`](https://huggingface.co/unsloth/Qwen3.8-27B-unsloth-bnb-4bit), NF4, 22.3 GB |
| adapter | [`MissawB/otaku-qwen38-27b-adapter`](https://huggingface.co/MissawB/otaku-qwen38-27b-adapter), LoRA `r=16`, 159 MB |
| decoding | greedy (`do_sample=False`), 256 new tokens max |
| thinking | disabled — the template pre-fills an empty `<think>` block |

The base is the one the adapter was **trained on**, not a lookalike. The
comparison switch does not load a second model: it calls
`PeftModel.disable_adapter()`, so both answers come from identical base weights
and differ only by the LoRA layers.

Greedy decoding means the same question always gives the same answer. That is
deliberate — it is the regime the evaluation gate measured in, so what you see
here is what was scored.

## What was measured

On **120 questions held out before training** and never seen by the model, each
asked with its own system prompt and language:

| | base | fine-tune |
|---|---|---|
| IDF-weighted recall | 0.3309 | **0.4312** |
| wins / losses / ties | | 72 / 33 / 15, *p* = 0.0002 |
| corrupted answers | 0/123 | 0/123 |

The headline metric is recall of the reference answer's content, each token
weighted by how rare it is in the corpus. It is **length-insensitive by
construction**: the same facts buried in filler score identically, so a verbose
model gains nothing from being verbose.

## What these numbers do NOT establish

- **The references come from the training distribution.** The adapter learned
  *which facts this corpus emphasises*, which is not the same as *knowing more
  about anime*. The held-out set was never trained on, so the measurement is
  honest — but it describes this distribution, not a general benchmark.
- Part of the gap is **form, not knowledge**: the base spends its token budget
  on preambles and bullet lists and gets cut off. In this Space the budget is
  the same for both, so you will see that directly.
- On "Who is the hero of Chainsaw Man?" the adapter **lists characters** instead
  of naming the hero. The base answers *that particular* question better.

Full details on the [adapter card](https://huggingface.co/MissawB/otaku-qwen38-27b-adapter).

## What you will actually see

Measured on this Space, 2026-09-09, before publishing it — so that nobody has to
discover it by surprise:

The adapter answers **short**, and it reproduces the phrasing templates of the
corpus it was trained on, including their defects. A real answer looked like:

> Trigger est un studio de production japonais réputé pour ses créations : Style
> visuel ultra-dynamique … **..** Ses projets phares sont : *Kill la Kill*, …

— note the doubled period and the slot-filling structure. Asked the isekai
question **in English**, it produced an English scaffold filled with French
content. Both are artifacts of a synthetically generated training set, learned
faithfully.

This sharpens the caveat above rather than contradicting it. The held-out
references come from the same generator, so recalling their content also means
recalling their form. The 0.43-vs-0.33 gap is real and was measured on unseen
questions — but part of what the adapter learned is a template, not knowledge.
The base, meanwhile, answers at length and confidently invents (it placed Fremy
Speeddraw in *Sword Art Online*; the adapter placed her in *Goblin Slayer*; she
is from *Rokka: Braves of the Six Flowers*, and **both are wrong**).

Try it and judge for yourself — that is what this Space is for.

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
