# Fine-tune otaku sur Qwen3.8-27B — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Réentraîner l'expert otaku en QLoRA sur Qwen3.8-27B et le servir comme adaptateur Ollama, avec retour arrière instantané vers le modèle stock.

**Architecture:** Un probe bloquant vérifie d'abord qu'Ollama applique un LoRA GGUF sur une base `qwen3_5`. L'entraînement tourne sur un A100 40 Go loué, depuis un script versionné. Une barrière d'évaluation compare fine-tune et stock hors ligne avant toute bascule. L'image `deploy/Dockerfile.llm` enregistre un second tag `otaku-qwen3.8:27b` = base + `ADAPTER`.

**Tech Stack:** TRL `SFTTrainer` + PEFT + bitsandbytes (4-bit NF4), `datasets`, `trackio`, llama.cpp `convert_lora_to_gguf.py`, Ollama `ADAPTER`.

**Spec:** [docs/specs/2026-08-26-otaku-finetune-qwen38-design.md](../specs/2026-08-26-otaku-finetune-qwen38-design.md)

## Écart assumé par rapport à la spec

La spec dit « QLoRA via Unsloth ». **Ce plan utilise TRL + PEFT**, en adaptant
`scripts/deploy/huggingface/hf_train_qwen35.py`.

Raison : ce script est éprouvé sur `qwen3_5`, l'architecture exacte de
Qwen3.8, et il porte déjà les trois pièges qui coûtent une session chacun — le
collator VLM que cette base impose, des `target_modules` qui ne doivent
matcher que la tour langage, et `model_init_kwargs` qui appartient à
`SFTConfig` et non au trainer. Le gain annoncé d'Unsloth (~1,5× plus rapide,
~50 % de VRAM en moins) ne compense pas l'introduction d'une pile jamais
exécutée ici, sur un entraînement payé à l'heure. À 40 Go de VRAM pour un 27B
en 4-bit, on n'est pas contraint par la mémoire.

Si ce choix est renversé, seule la Task 2 change.

## Global Constraints

- Base : `Qwen/Qwen3.8-27B`. Architecture `qwen3_5`, 64 couches, 4 têtes KV, `head_dim` 256.
- Dataset : `MissawB/otaku-expert-dataset`, 39 392 exemples, 100 % français, colonnes `instruction`/`input`/`output`/`language`/`turns`.
- QLoRA 4-bit NF4, `r=16`, `lora_alpha=32`. `target_modules` = **tour langage uniquement** (`q_proj`, `k_proj`, `v_proj`, `o_proj`, `gate_proj`, `up_proj`, `down_proj`) — les blocs vision utilisent des noms fusionnés `qkv`/`proj`/`linear_fc*` et ne doivent pas être touchés.
- **`HF_TOKEN` se lit explicitement depuis l'environnement.** Le CLI `hf` est authentifié en `svc-n8n` (lecture seule) ; le jeton d'écriture `MissawB` n'existe que dans `.env`. Se fier à l'authentification par défaut fait échouer le `push_to_hub` **après** les heures de GPU payées.
- Le tag servi a une source de vérité unique : `LLM_OLLAMA_MODEL` dans `backend/core/utils/local_models.py`. Aucun `LLM_MODEL_NAME` dans `deployments.yaml`.
- `num_ctx` reste à **4096** sur les deux tags. Le KV de cette base coûte 256 KiB/token ; le budget est ~20,0 GiB sur 22,0.
- **Les deux tags ne cohabitent pas en VRAM** (2 × 16,8 GiB). La comparaison A/B est hors ligne, jamais sur l'instance de production.
- Ollama épinglé `0.32.15` par `deploy/Dockerfile.llm` — c'est cette version que le probe doit utiliser.
- Aucune opération n'est lancée sur le compte GCP.

---

### Task 1: Probe bloquant — Ollama applique-t-il un LoRA GGUF sur `qwen3_5` ?

La documentation Ollama liste Llama, Mistral et Gemma pour les adaptateurs
safetensors ; `qwen3_5` n'y figure pas. Elle prévient que si la base n'est pas
celle de l'entraînement, « le comportement sera erratique ». Découvrir le refus
**après** l'entraînement coûterait 25 h et 20 à 50 $. Ce probe coûte une heure
de location.

Il valide aussi, gratuitement, le pin `OLLAMA_VERSION=0.32.15` qui n'a jamais
démarré sur autre chose qu'un poste de dev.

**Files:**
- Create: `scripts/training/probe_ollama_adapter.sh`

**Interfaces:**
- Consumes: `scripts/training/train_otaku_qwen38.py` (Task 2), en mode `SMOKE=1`.
- Produces: un verdict booléen `ADAPTER_SUPPORTED`. La Task 5 en dépend ; s'il est faux, tout le plan bascule sur le repli fusionné décrit dans la spec.

> **Ordre d'exécution : la Task 2 s'écrit AVANT cette task-ci.** Écrire le
> script d'entraînement ne coûte rien ; ce probe est la première étape qui
> dépense de l'argent, et c'est ELLE que le mot « bloquant » désigne. Le probe
> réutilise le script en mode fumée plutôt que d'entretenir une seconde recette
> d'entraînement qui divergerait de la vraie.

- [ ] **Step 1: Écrire le probe**

L'ébauche qui figurait ici a été **remplacée par le script committé**,
`scripts/training/probe_ollama_adapter.sh`, qui fait autorité. Le recopier ici
garantissait deux versions divergentes de la même recette. Ce que le script
committé fait et que l'ébauche ne faisait pas, chaque point ayant coûté un
échec tardif dans la revue :

- `OLLAMA_VERSION` et le tag de base sont **lus dans `deploy/Dockerfile.llm`**
  au lieu d'être recopiés à la main (gardé par
  `tests/deploy/test_probe_matches_the_llm_image.py`) ;
- l'outillage de conversion — clone de llama.cpp, config HF, contrôle de
  l'architecture — passe **avant** l'entraînement de fumée : le risque neuf
  coûte deux minutes, l'entraînement coûte ~54 Go et une heure de GPU ;
- l'entraînement de fumée est lancé par **`uv run`**, seul à honorer le bloc
  PEP 723 du script ;
- le Modelfile écrit est **exactement** celui de la Task 5, `TEMPLATE` ChatML et
  `PARAMETER stop` compris ;
- la version d'Ollama installée est **comparée** à celle demandée, et la boucle
  d'attente échoue explicitement.

- [ ] **Step 2: Lancer le probe sur la machine louée**

```bash
SMOKE=1 bash scripts/training/probe_ollama_adapter.sh 2>&1 | tee probe.log
```

- [ ] **Step 3: Lire le verdict**

Trois conditions, **toutes obligatoires** :

1. Étape 3 : la base répond, et le log porte `library=cuda` avec un `eval rate`
   supérieur à 15 tok/s. En dessous, c'est un repli CPU déguisé et le pin
   `0.32.15` est à revoir avant toute autre chose.
2. Étape 6 : `ollama create probe-adapter` termine sans erreur.
3. Étape 6 : `probe-adapter` produit du texte cohérent. Un charabia ici est le
   « comportement erratique » annoncé par la documentation — l'adaptateur n'est
   pas réellement supporté, même si `create` a réussi. C'est le piège : la
   commande peut passer sans que l'inférence soit valide.

- [ ] **Step 4: Si le verdict est négatif, arrêter et rapporter**

Ne pas enchaîner sur l'entraînement complet. Le plan bascule sur le repli
fusionné de la spec : Task 5 change (un seul tag, remplaçant le stock), et on
perd le retour arrière. C'est une décision à rendre par l'humain, pas à glisser.

- [ ] **Step 5: Commit**

```bash
git add scripts/training/probe_ollama_adapter.sh
git commit -m "chore(finetune): probe l adapter Ollama avant de payer 25 h de GPU"
```

---

### Task 2: Script d'entraînement

Adaptation de `scripts/deploy/huggingface/hf_train_qwen35.py`, qui tourne déjà
sur cette famille d'architecture. Les différences tiennent en quatre points :
la base, le dépôt de publication, le lancement (machine louée et non HF Jobs),
et la lecture explicite de `HF_TOKEN`.

**Files:**
- Create: `scripts/training/train_otaku_qwen38.py`
- Create: `tests/mlops/test_train_otaku_qwen38.py`

**Interfaces:**
- Consumes: rien.
- Produits: un adaptateur PEFT dans `./otaku-qwen38-27b-adapter`, publié sur `MissawB/otaku-qwen38-27b-adapter`. Les Tasks 3 et 4 le consomment.

- [ ] **Step 1: Écrire les tests qui échouent**

Ce sont des tests **statiques** : on ne lance pas un entraînement de 25 h dans
une suite de tests. Ils gardent les pièges connus, ceux qui produisent un
adaptateur inservable sans le moindre message d'erreur.

```python
# tests/mlops/test_train_otaku_qwen38.py
"""Gardes statiques sur la recette d'entraînement.

Aucun de ces pièges ne lève d'erreur à l'exécution : ils produisent un
adaptateur qui s'entraîne proprement et que personne ne peut servir. C'est
exactement ce qui s'est passé en juillet.
"""

import pathlib
import re

SCRIPT = (
    pathlib.Path(__file__).resolve().parents[2]
    / "scripts" / "training" / "train_otaku_qwen38.py"
).read_text(encoding="utf-8")


def test_trains_on_the_base_the_image_actually_serves():
    """Un LoRA est lié à l'architecture de sa base. En juillet, l'adaptateur
    publié visait Qwen2.5-7B alors que le produit servait autre chose : il ne
    pouvait être chargé nulle part."""
    assert 'BASE_MODEL = os.getenv("BASE_MODEL", "Qwen/Qwen3.8-27B")' in SCRIPT


def test_the_hub_repo_names_the_base_it_belongs_to():
    """`otaku-qwen-7b-adapter` contenait un LoRA sur une base qui n'était pas
    celle du nom. Le dépôt doit être honnête."""
    assert "otaku-qwen38-27b-adapter" in SCRIPT


def test_lora_targets_the_language_tower_only():
    """Cette base est multimodale. Les blocs vision utilisent des noms fusionnés
    (`qkv`, `proj`, `linear_fc*`) ; les matcher entraînerait l'encodeur visuel
    au passage, sans que rien ne le signale."""
    for module in ("q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"):
        assert f'"{module}"' in SCRIPT
    for forbidden in ('"qkv"', '"linear_fc1"', '"linear_fc2"'):
        assert forbidden not in SCRIPT


def test_model_init_kwargs_is_on_the_config_not_the_trainer():
    """Dans TRL courant, le passer à SFTTrainer lève TypeError. Le piège a déjà
    coûté une session."""
    config_block = SCRIPT[SCRIPT.index("SFTConfig(") : SCRIPT.index("peft_config")]
    assert "model_init_kwargs" in config_block


def test_hf_token_is_read_explicitly():
    """Le CLI `hf` est authentifié en svc-n8n (lecture seule) ; le jeton
    d'écriture MissawB ne vit que dans l'environnement. S'appuyer sur
    l'authentification par défaut fait échouer le push APRÈS les heures payées."""
    assert re.search(r'os\.environ\[\s*"HF_TOKEN"\s*\]|os\.getenv\(\s*"HF_TOKEN"', SCRIPT)
    assert "hub_token" in SCRIPT


def test_a_smoke_mode_exists_and_is_opt_in():
    """`max_steps=100` en dur avait fait de CHAQUE run un test de fumée. Le mode
    doit exister — le probe de la Task 1 s'en sert — mais rester opt-in."""
    assert 'SMOKE = os.getenv("SMOKE"' in SCRIPT
    assert "max_steps=5 if SMOKE else -1" in SCRIPT


def test_a_held_out_split_is_reserved_for_the_evaluation_gate():
    """La barrière d'évaluation de la Task 3 a besoin d'exemples que le modèle
    n'a jamais vus. Une graine fixe rend la découpe reproductible."""
    assert "train_test_split" in SCRIPT
    assert "seed=42" in SCRIPT
```

- [ ] **Step 2: Lancer les tests pour vérifier qu'ils échouent**

Run: `.venv/Scripts/python -m pytest tests/mlops/test_train_otaku_qwen38.py -v`
Expected: FAIL — `FileNotFoundError: scripts/training/train_otaku_qwen38.py`

- [ ] **Step 3: Écrire le script**

Copier `scripts/deploy/huggingface/hf_train_qwen35.py` et appliquer exactement
ces changements, en conservant tout le reste (la fonction `to_messages`, les
deux invites système, la configuration NF4, la `LoraConfig`) :

```python
BASE_MODEL = os.getenv("BASE_MODEL", "Qwen/Qwen3.8-27B")
DATASET = os.getenv("DATASET", "MissawB/otaku-expert-dataset")
HUB_MODEL_ID = os.getenv("HUB_MODEL_ID", "MissawB/otaku-qwen38-27b-adapter")

# Le CLI `hf` de ce poste est authentifie en svc-n8n (lecture seule). Le jeton
# d'ecriture MissawB ne vit que dans l'environnement. On le lit ICI et on le
# passe explicitement a TRL : sans ca, push_to_hub echoue a la FIN d'un
# entrainement de 25 h deja paye.
HF_TOKEN = os.getenv("HF_TOKEN")
if not SMOKE and not HF_TOKEN:
    raise SystemExit(
        "HF_TOKEN absent. L'entrainement irait au bout puis echouerait a la "
        "publication. Exporte le jeton d'ecriture MissawB avant de lancer."
    )
```

Dans `SFTConfig`, remplacer le bloc de sortie et de publication :

```python
    output_dir="otaku-qwen38-27b-adapter",
    push_to_hub=not SMOKE,
    hub_model_id=HUB_MODEL_ID,
    hub_token=HF_TOKEN,
    hub_strategy="every_save",
    run_name="qwen38-27b-otaku-sft" + ("-smoke" if SMOKE else ""),
```

Et ajuster la taille de lot pour un 27B sur 40 Go — le 9B tenait `4 × 8` :

```python
    # 27B en 4-bit sur A100 40 Go : le lot par device descend, l'accumulation
    # monte pour garder un lot effectif de 32.
    per_device_train_batch_size=1,
    gradient_accumulation_steps=32,
```

**Sur la recommandation « garder au moins 75 % de données de raisonnement » de
la documentation Unsloth :** elle ne s'applique pas ici et il ne faut pas
l'appliquer de force. Elle vise à préserver la capacité de raisonnement d'un
modèle qu'on spécialise sur des réponses directes. Notre jeu n'est pas de
style raisonnement — c'est 80 % de faits relationnels otaku ancrés dans les
champs `description`/`biography` réels. Y injecter du raisonnement synthétique
pour atteindre un ratio reproduirait exactement la faute de juillet : des
données fabriquées dont le modèle apprend la forme. La barrière de la Task 3
est le garde-fou retenu à la place ; si le fine-tune perd en cohérence, elle
le verra.

Remplacer enfin le docstring de tête : il décrit un lancement par `hf jobs`,
qui n'est pas le chemin retenu. Documenter le lancement réel :

```bash
    HF_TOKEN=... SMOKE=1 python scripts/training/train_otaku_qwen38.py   # fumee
    HF_TOKEN=... python scripts/training/train_otaku_qwen38.py           # reel
```

- [ ] **Step 4: Lancer les tests**

Run: `.venv/Scripts/python -m pytest tests/mlops/test_train_otaku_qwen38.py -v`
Expected: PASS (7 tests)

- [ ] **Step 5: Commit**

```bash
git add scripts/training/train_otaku_qwen38.py tests/mlops/test_train_otaku_qwen38.py
git commit -m "feat(finetune): recette QLoRA pour qwen3.8-27b, gardes statiques compris"
```

---

### Task 3: Barrière d'évaluation

C'est la pièce que juillet n'avait pas. Le fine-tune avait été découvert
corrompu **après** avoir été servi.

**Files:**
- Create: `scripts/training/evaluate_otaku_adapter.py`
- Create: `tests/mlops/test_otaku_corruption_detector.py`

**Interfaces:**
- Consumes: l'adaptateur de la Task 2 ; les deux tags Ollama.
- Produces: `detect_corruption(text: str) -> list[str]` (liste des motifs détectés, vide si propre) et un code de sortie 0/1 servant de go/no-go à la Task 5.

- [ ] **Step 1: Écrire les tests du détecteur**

Le détecteur vise le mode d'échec **précis** observé en juillet, avec les
chaînes réelles relevées à l'époque.

```python
# tests/mlops/test_otaku_corruption_detector.py
"""Le detecteur vise le mode d'echec de juillet, pas une notion vague de qualite.

Sortie reelle de `otaku-qwen:7b` a l'epoque : « Le heros est Izanagi Eikichi1
… suivantes :23 ans … auprès 0 … pas moins1400 votes d'admiration2 …
incontournable22 ». Chiffres colles aux mots, noms propres inventes.
"""

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "scripts" / "training"))

from evaluate_otaku_adapter import detect_corruption


def test_flags_digits_glued_to_words():
    corrupted = "Le heros est Izanagi Eikichi1 et il jouit d'une popularite22"
    assert "digits_glued_to_words" in detect_corruption(corrupted)


def test_flags_digits_glued_after_punctuation():
    assert "digits_glued_to_words" in detect_corruption("les suivantes :23 ans")


def test_accepts_a_clean_grounded_answer():
    clean = "Le heros de Chainsaw Man est Denji, un jeune homme endette."
    assert detect_corruption(clean) == []


def test_accepts_legitimate_numbers_with_spacing():
    """Une annee ou un compte correctement espace n'est PAS le motif de panne.
    Un detecteur qui les signale rendrait la barriere inutilisable."""
    assert detect_corruption("Diffuse en 2022, il compte 12 episodes.") == []
```

- [ ] **Step 2: Lancer les tests pour vérifier qu'ils échouent**

Run: `.venv/Scripts/python -m pytest tests/mlops/test_otaku_corruption_detector.py -v`
Expected: FAIL — `ModuleNotFoundError: evaluate_otaku_adapter`

- [ ] **Step 3: Écrire l'évaluateur**

```python
#!/usr/bin/env python3
"""Barriere d'evaluation : le fine-tune est-il servable ?

En juillet, l'adaptateur otaku a ete decouvert corrompu APRES avoir ete servi.
Ce script est ce qui manquait. Il tourne sur la machine louee, ou les deux tags
peuvent etre charges successivement -- JAMAIS sur l'instance de production, ou
2 x 16,8 GiB ne tiennent pas sur une carte de 22,0.
"""

import argparse
import json
import re
import sys
import urllib.request

# Un chiffre colle a une lettre ou a une ponctuation, dans les deux sens.
# C'est la signature exacte des emplacements numeriques remplis au hasard.
_GLUED_DIGITS = re.compile(r"(?:[A-Za-zÀ-ÿ][0-9])|(?:[:,;][0-9])|(?:[0-9][A-Za-zÀ-ÿ])")

# Questions a reponse connue. La premiere est celle sur laquelle juillet a
# echoue : elle reste en tete, comme temoin.
PROBES = [
    ("Qui est le heros de Chainsaw Man ?", ["denji"]),
    ("Qui a cree Naruto ?", ["kishimoto"]),
    ("Dans quel studio a ete produit Cowboy Bebop ?", ["sunrise"]),
]


def detect_corruption(text: str) -> list[str]:
    """Motifs de corruption trouves dans `text`. Liste vide = propre."""
    found = []
    if _GLUED_DIGITS.search(text):
        found.append("digits_glued_to_words")
    return found


def ask(base_url: str, model: str, prompt: str) -> str:
    body = json.dumps(
        {"model": model, "prompt": prompt, "stream": False,
         "options": {"num_predict": 200}}
    ).encode()
    req = urllib.request.Request(
        f"{base_url}/api/generate", data=body,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=180) as res:
        return json.load(res).get("response", "")


def score(base_url: str, model: str) -> tuple[int, int]:
    """(reponses correctes, reponses corrompues) sur les sondes."""
    correct = corrupted = 0
    for prompt, expected in PROBES:
        answer = ask(base_url, model, prompt)
        flags = detect_corruption(answer)
        ok = any(e in answer.lower() for e in expected)
        correct += ok
        corrupted += bool(flags)
        print(f"  [{model}] {prompt}\n    -> {answer[:160]}")
        print(f"       correct={ok} corruption={flags or 'aucune'}")
    return correct, corrupted


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--base-url", default="http://127.0.0.1:11434")
    p.add_argument("--stock", default="qwen3.8:27b")
    p.add_argument("--finetune", default="otaku-qwen3.8:27b")
    args = p.parse_args()

    print("== stock ==")
    stock_ok, stock_bad = score(args.base_url, args.stock)
    print("== fine-tune ==")
    ft_ok, ft_bad = score(args.base_url, args.finetune)

    print(f"\nstock     : {stock_ok}/{len(PROBES)} corrects, {stock_bad} corrompues")
    print(f"fine-tune : {ft_ok}/{len(PROBES)} corrects, {ft_bad} corrompues")

    # Go/no-go. Deux conditions, pas une : un modele peut etre correct ET
    # corrompu dans sa formulation, c'etait le cas en juillet.
    if ft_bad > 0:
        print("\nNO-GO : corruption detectee dans les reponses du fine-tune.")
        return 1
    if ft_ok < stock_ok:
        print("\nNO-GO : le fine-tune fait moins bien que le stock.")
        return 1
    print("\nGO : le fine-tune est servable.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: Lancer les tests**

Run: `.venv/Scripts/python -m pytest tests/mlops/test_otaku_corruption_detector.py -v`
Expected: PASS (4 tests)

- [ ] **Step 5: Commit**

```bash
git add scripts/training/evaluate_otaku_adapter.py tests/mlops/test_otaku_corruption_detector.py
git commit -m "feat(finetune): barriere d evaluation, la piece que juillet n avait pas"
```

---

### Task 4: Conversion GGUF et publication

**Files:**
- Create: `scripts/training/export_otaku_adapter.sh`

**Interfaces:**
- Consumes: l'adaptateur PEFT de la Task 2.
- Produces: `otaku-adapter.gguf` publié sur `MissawB/otaku-qwen38-27b-adapter`, consommé par la Task 5.

- [ ] **Step 1: Écrire le script d'export**

```bash
#!/usr/bin/env bash
# scripts/training/export_otaku_adapter.sh
#
# NE PAS fusionner sur Cloud Build : la chaine y tourne sur E2_HIGHCPU_32
# (32 Go de RAM), ce qui passait pour un 7B (~15 Go en fp16) mais pas pour un
# 27B (~54 Go). On exporte l'ADAPTATEUR SEUL depuis la machine d'entrainement,
# ou il ne pese que quelques centaines de Mo.
set -euo pipefail

ADAPTER_DIR="${ADAPTER_DIR:-./otaku-qwen38-27b-adapter}"
BASE_TAG="${BASE_TAG:-qwen3.8:27b}"
OUT="${OUT:-./otaku-adapter.gguf}"
REPO="${REPO:-MissawB/otaku-qwen38-27b-adapter}"

: "${HF_TOKEN:?HF_TOKEN absent -- le CLI hf est en svc-n8n (lecture seule), il faut le jeton d ecriture MissawB}"

git clone --depth 1 https://github.com/ggml-org/llama.cpp /tmp/llama.cpp
pip install -r /tmp/llama.cpp/requirements/requirements-convert_lora_to_gguf.txt
python /tmp/llama.cpp/convert_lora_to_gguf.py \
  --base "$BASE_TAG" "$ADAPTER_DIR" --outfile "$OUT"

ls -la "$OUT"
HF_TOKEN="$HF_TOKEN" hf upload "$REPO" "$OUT" "$(basename "$OUT")"
```

- [ ] **Step 2: Rendre exécutable et vérifier la syntaxe**

Run: `bash -n scripts/training/export_otaku_adapter.sh`
Expected: aucune sortie (syntaxe valide)

- [ ] **Step 3: Commit**

```bash
git add scripts/training/export_otaku_adapter.sh
git commit -m "feat(finetune): exporter l adapter en GGUF sans fusionner 54 Go"
```

---

### Task 5: Second tag dans l'image

**À ne faire qu'après un verdict GO de la Task 3.** Un adaptateur corrompu baké
dans l'image est exactement la situation de juillet.

**Files:**
- Modify: `deploy/Dockerfile.llm`
- Modify: `tests/deploy/test_llm_model_tag_is_baked.py`
- Modify: `tests/deploy/test_llm_image_serves_a_model.py`

**Interfaces:**
- Consumes: l'adaptateur GGUF publié (Task 4), le verdict GO (Task 3).
- Produces: le tag `otaku-qwen3.8:27b` servable par bascule de `LLM_MODEL_NAME`.

- [ ] **Step 1: Écrire les tests qui échouent**

Ajouter à `tests/deploy/test_llm_image_serves_a_model.py` :

```python
def test_the_finetune_is_a_second_tag_not_a_replacement():
    """Le modele stock est le TEMOIN. C'est lui qui a permis de prouver, en
    juillet, que la faute venait de l'adaptateur et non de la pile de service.
    Le remplacer priverait le projet de son seul instrument de diagnostic."""
    assert "ARG OLLAMA_MODEL=qwen3.8:27b" in DOCKERFILE
    assert "ARG FINETUNE_MODEL=otaku-qwen3.8:27b" in DOCKERFILE


def test_the_finetune_tag_is_built_from_the_stock_base_plus_an_adapter():
    """Un LoRA est lie a l'architecture de sa base. `FROM` doit nommer la base
    servie, sinon le comportement est erratique -- la documentation Ollama le
    dit explicitement."""
    assert "ADAPTER" in DOCKERFILE
    recipe = DOCKERFILE[DOCKERFILE.index("FINETUNE_MODEL") :]
    assert "otaku-adapter.gguf" in recipe


def test_the_finetune_tag_repeats_the_context_cap_and_the_chatml_frame():
    """RIEN n'est herite par un Modelfile derive : ni num_ctx, ni TEMPLATE, ni
    les PARAMETER stop. Sans num_ctx la carte deborde. Sans cadre ChatML, le
    modele genere jusqu'au bout de sa fenetre : le client abandonne a 90 s avec
    ZERO token rendu et rien dans les logs ne dit pourquoi -- ce depot a deja
    paye exactement ca sur le brain. Le tag stock bake bien un TEMPLATE
    (Dockerfile.llm:78-81) ; le fine-tune doit le REPETER, pas en heriter."""
    recipe = DOCKERFILE[DOCKERFILE.index("FINETUNE_MODEL") :]
    assert recipe.count("PARAMETER num_ctx 4096") >= 1
    assert 'PARAMETER stop "<|im_start|>"' in recipe
    assert 'PARAMETER stop "<|im_end|>"' in recipe
    assert "TEMPLATE" in recipe
    for placeholder in ("{{ .System }}", "{{ .Prompt }}", "{{ .Response }}"):
        assert placeholder in recipe
```

Et étendre `BAKED_ARGS` dans `tests/deploy/test_llm_model_tag_is_baked.py` :

```python
BAKED_ARGS = ("OLLAMA_MODEL", "GUARDRAIL_MODEL", "FINETUNE_MODEL")
```

- [ ] **Step 2: Lancer les tests pour vérifier qu'ils échouent**

Run: `.venv/Scripts/python -m pytest tests/deploy/test_llm_image_serves_a_model.py tests/deploy/test_llm_model_tag_is_baked.py -v`
Expected: FAIL — `ARG FINETUNE_MODEL` absent du Dockerfile.

- [ ] **Step 3: Ajouter le second tag au Dockerfile**

Après le bloc qui enregistre `OLLAMA_MODEL`, dans `deploy/Dockerfile.llm` :

```dockerfile
# Le fine-tune otaku, servi comme ADAPTATEUR et non comme modele fusionne.
# Un modele fusionne pesant 18 Go, l'image ne peut pas en porter deux : servir
# le fine-tune signifierait REMPLACER le stock, sans retour arriere. Or c'est
# le stock qui a permis de prouver, en juillet, que la faute venait de
# l'adaptateur et non de la pile de service. L'adaptateur pese quelques
# centaines de Mo : les deux tags cohabitent sur disque.
#
# ATTENTION : ils ne cohabitent PAS en VRAM (2 x 16,8 GiB sur une carte de
# 22,0). LLM_MODEL_NAME en selectionne UN. La comparaison A/B est hors ligne.
ARG FINETUNE_MODEL=otaku-qwen3.8:27b
ENV FINETUNE_MODEL=${FINETUNE_MODEL}
ARG ADAPTER_REPO=MissawB/otaku-qwen38-27b-adapter

ADD https://huggingface.co/${ADAPTER_REPO}/resolve/main/otaku-adapter.gguf \
    /opt/gguf/otaku-adapter.gguf

# num_ctx, les jetons d'arret ET le TEMPLATE sont REPETES, pas herites : un
# Modelfile derive ne reprend AUCUN parametre de sa source. num_ctx est le garde
# du budget VRAM (256 KiB par token sur cette base) ; sans le cadre ChatML, le
# modele genere jusqu'au bout de sa fenetre, le client abandonne a 90 s avec zero
# token rendu et rien dans les logs ne dit pourquoi. Le tag stock bake ce
# TEMPLATE (Dockerfile.llm) -- c'est exactement celui-ci qu'on recopie.
RUN ollama serve & \
    OLLAMA_PID=$!; \
    for _ in $(seq 1 30); do ollama list >/dev/null 2>&1 && break; sleep 1; done; \
    { \
      printf 'FROM %s\n' "$OLLAMA_MODEL"; \
      printf 'ADAPTER /opt/gguf/otaku-adapter.gguf\n'; \
      printf 'PARAMETER num_ctx 4096\n'; \
      printf 'PARAMETER stop "<|im_start|>"\nPARAMETER stop "<|im_end|>"\n'; \
      printf 'TEMPLATE """{{ if .System }}<|im_start|>system\n{{ .System }}<|im_end|>\n{{ end }}{{ if .Prompt }}<|im_start|>user\n{{ .Prompt }}<|im_end|>\n{{ end }}<|im_start|>assistant\n{{ .Response }}<|im_end|>\n"""\n'; \
    } > /tmp/Modelfile.otaku \
    && ollama create "$FINETUNE_MODEL" -f /tmp/Modelfile.otaku \
    && ollama show "$FINETUNE_MODEL" --modelfile > /tmp/otaku.shown \
    && grep -q 'num_ctx 4096' /tmp/otaku.shown \
    && grep -q 'ADAPTER' /tmp/otaku.shown \
    && grep -q 'PARAMETER stop' /tmp/otaku.shown \
    && grep -q 'TEMPLATE' /tmp/otaku.shown \
    && grep -q 'im_end' /tmp/otaku.shown \
    && ollama list \
    && kill "$OLLAMA_PID"
```

> Le probe de la Task 1 ecrit deja **exactement ce Modelfile** (`ADAPTER` mis a
> part le chemin) : c'est ce qui rend son troisieme critere de verdict lisible.
> Si l'un des deux change, l'autre doit suivre, sinon le verdict ne porte plus
> sur la configuration servie.

- [ ] **Step 4: Lancer les tests**

Run: `.venv/Scripts/python -m pytest tests/deploy/ -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add deploy/Dockerfile.llm tests/deploy/
git commit -m "feat(finetune): second tag otaku, le stock reste le temoin"
```

---

## Vérification finale

- [ ] Le verdict de la Task 1 est consigné dans la spec (supporté ou repli fusionné).
- [ ] `scripts/training/evaluate_otaku_adapter.py` a rendu **GO** sur la machine louée, avec sa sortie conservée.
- [ ] Après déploiement manuel : basculer par `gcloud run services update animetix-llm --update-env-vars=LLM_MODEL_NAME=otaku-qwen3.8:27b`, puis **un vrai POST de génération** — pas un `/health`, qui ne mesure que la joignabilité.
- [ ] Vérifier dans les logs que le tag résident est bien le fine-tune et qu'un **seul** gros modèle est chargé (`msg="new model will fit"`, `available` cohérent avec ~20,0 GiB utilisés).
- [ ] Retour arrière vérifié : remettre `LLM_MODEL_NAME=qwen3.8:27b` et confirmer que la génération repart sur le stock sans rebuild.
