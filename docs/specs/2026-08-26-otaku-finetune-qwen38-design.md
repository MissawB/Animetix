# Fine-tune otaku sur Qwen3.8-27B — servi comme adaptateur, pas comme modèle

Date : 2026-08-26
Statut : design proposé, en attente de relecture

## Problème

Le fine-tune otaku existe depuis juillet et n'a jamais servi. Deux causes,
distinctes :

1. **Il produisait du texte corrompu.** Servi à l'identique de sa base (même
   image, même Q4_K_M, même gabarit ChatML), il injectait des chiffres en
   milieu de mot et inventait des personnages — « Izanagi Eikichi1 » comme
   héros de Chainsaw Man — là où le modèle stock répondait « Denji »
   proprement. Diagnostic inscrit dans `local_models.py` : il avait mémorisé
   la forme templatée de son jeu synthétique et remplissait les emplacements
   numériques au hasard. Écartés d'abord : dérive de tokenizer (adaptateur et
   base partagent les 22 mêmes jetons ajoutés) et contamination du jeu
   (1 ligne sur 100 correspond au motif, et c'est une formule mathématique).
2. **Sa base n'était plus servie.** L'adaptateur est lié à l'architecture de
   sa base ; il ne peut pas être greffé ailleurs.

Le jeu de données a été assaini et republié (`MissawB/otaku-expert-dataset`,
PR #87, 39,4 K exemples, 12,4 Mo, 100 % français) mais n'a **jamais** servi à
un réentraînement, faute de GPU.

Depuis l'extraction du service de texte (2026-08-26), la base servie est
`qwen3.8:27b`. Le LoRA de juillet est définitivement caduc.

## Décision

Réentraîner l'expert otaku sur Qwen3.8-27B en QLoRA via Unsloth, sur un A100
40 Go loué à l'heure, et **le servir comme adaptateur Ollama** plutôt que comme
un modèle fusionné.

### Pourquoi un adaptateur et non un modèle fusionné

Un modèle fusionné pèse autant que la base — ~18 Go. L'image ne peut pas en
porter deux : servir le fine-tune signifierait **remplacer** le stock, sans
retour arrière possible sans rebuild, et en perdant le modèle de contrôle.

Or ce modèle de contrôle est exactement ce qui a permis, en juillet, de prouver
que la faute venait de l'adaptateur et non de la pile de service. Le perdre
maintenant, c'est se priver du seul instrument de diagnostic qui a fonctionné.

Un adaptateur LoRA pèse quelques centaines de Mo. L'image bake la base une fois
et enregistre **deux tags** : `qwen3.8:27b` (stock) et `otaku-qwen3.8:27b`
(base + `ADAPTER`). La bascule est un changement de `LLM_MODEL_NAME`, le retour
arrière est instantané, et les deux restent comparables.

Options écartées :

- **Fusionner et rebaker en remplaçant le stock** — reste le repli si le probe
  d'adaptateur échoue (voir Risques). Certain de fonctionner, mais sans retour
  arrière et sans contrôle.
- **Deux services Cloud Run** — vrai A/B, mais double le coût GPU et les
  démarrages à froid, ce que l'extraction du LLM venait précisément de
  supprimer.
- **Entraîner sur GCP** — impossible : `GPUS_ALL_REGIONS` est à 0 sur le
  projet, et `NVIDIA_A100_GPUS` à 0 dans les trois régions vérifiées. C'est le
  plafond qui lie, malgré un quota L4 régional à 1.

## Contrainte de VRAM : les deux tags ne cohabitent pas

La carte fait 22,0 GiB et le budget actuel en consomme ~20,0 (16,8 de poids,
1,0 de KV à `num_ctx 4096`, ~1,5 pour le guardrail, ~0,7 de buffers).

Stock et fine-tune partagent la même base, mais Ollama en chargerait **deux
instances** : 2 × 16,8 GiB ne tient pas. Conséquence de conception, à ne pas
découvrir en production :

- `LLM_MODEL_NAME` sélectionne **un** tag ; l'autre reste sur disque.
- La comparaison A/B **ne tourne pas sur l'instance de production**. Elle
  appartient à l'étape d'évaluation, hors ligne, sur la machine louée où les
  deux peuvent être chargés successivement.
- `OLLAMA_MAX_LOADED_MODELS` doit rester à 2 au plus (un gros + le guardrail).

## Composants

### 1. Entraînement — machine louée, script versionné

Un A100 40 Go loué à l'heure (RunPod, Lambda ou vast.ai). QLoRA via Unsloth,
qui annonce ~1,5× plus rapide et ~50 % de VRAM en moins qu'un montage FA2, et
donne 24 Go comme plancher pour du 27B en QLoRA — 40 Go laisse de la marge.

Le script d'entraînement est **versionné dans le dépôt**, sous
`scripts/training/train_otaku_qwen38.py`, pas tapé dans un notebook. C'est ce
qui rend l'entraînement rejouable et la recette auditable ; juillet n'avait
laissé aucune trace reproductible. Il ne rejoint PAS
`scripts/deploy/gcp/`, qui vise Vertex AI — plateforme dont le quota est à
zéro et que ce design n'utilise pas.

Ordre de grandeur : 39,4 K exemples sur un 27B en QLoRA ≈ 15 à 25 h pour une
époque, soit ~20 à 50 $. À mesurer sur les cent premiers pas avant de lancer
l'époque complète — une extrapolation vaut mieux qu'une facture surprise.

Point de recette explicite dans la documentation Unsloth : pour préserver la
capacité de raisonnement, mélanger des exemples de style raisonnement avec des
réponses directes et garder au moins 75 % de données de raisonnement.

### 2. Barrière d'évaluation — la pièce que juillet n'avait pas

Le fine-tune de juillet a été découvert corrompu **après** avoir été servi.
Cette barrière existe pour que ça ne se reproduise pas.

- Un **jeu retenu**, extrait du dataset avant l'entraînement et jamais vu par
  le modèle.
- Un test qui pose les mêmes questions **au fine-tune et au stock**, sur des
  cas à réponse connue (« qui est le héros de Chainsaw Man ? » est le cas
  canonique : c'est celui sur lequel juillet a échoué).
- Un détecteur du mode d'échec précis déjà observé : chiffres injectés en
  milieu de mot, noms propres inventés.
- Un **go/no-go explicite**. Le fine-tune ne devient servable que s'il fait au
  moins aussi bien que le stock sur ce jeu. Sinon on garde le stock et on
  retourne au dataset — pas au serveur.

### 3. Export et publication

Unsloth exporte l'adaptateur ; `convert_lora_to_gguf.py` de llama.cpp le
convertit en GGUF. L'artefact est publié sur le Hub sous `MissawB/`.

**Ne pas fusionner sur Cloud Build.** La chaîne actuelle fusionne les LoRA sur
`E2_HIGHCPU_32`, soit 32 Go de RAM. Ça passait pour un 7B (~15 Go en fp16) ;
un 27B en fp16 pèse ~54 Go et n'y tiendrait pas. L'export depuis la machine
d'entraînement contourne le problème au lieu de payer une machine plus grosse.

### 4. Service — un second tag dans la même image

`deploy/Dockerfile.llm` récupère l'adaptateur GGUF et enregistre un second tag :

```dockerfile
FROM qwen3.8:27b
ADAPTER /opt/gguf/otaku-adapter.gguf
PARAMETER num_ctx 4096
<mêmes PARAMETER stop et TEMPLATE ChatML que le tag stock>
```

Le `num_ctx` et les jetons d'arrêt sont **répétés**, pas hérités : un `FROM`
nu laisse le modèle générer jusqu'au bout de sa fenêtre et mourir sur le
timeout client à zéro token rendu, et `num_ctx` est le garde du budget VRAM.

Le garde de tag existant (`tests/deploy/test_llm_model_tag_is_baked.py`) doit
couvrir le nouveau tag : un tag demandé mais non registré donne un 404 Ollama
que rien en aval ne distingue d'une panne de service.

## Risques et ce qu'on en fait

**Ollama peut refuser l'adaptateur — TRANCHÉ le 2026-08-26 : `ADAPTER_SUPPORTED
= OUI`.** La documentation disait que `ADAPTER` accepte le GGUF, mais les
architectures listées pour les adaptateurs safetensors sont anciennes (Llama,
Mistral, Gemma) — `qwen3_5` n'y figurait pas. Elle prévenait aussi que si la
base n'est pas celle sur laquelle l'adaptateur a été entraîné, « le
comportement sera erratique ». Le volet local
(`scripts/training/probe_ollama_adapter_local.sh`) a tourné et tranche le
mécanisme sur quatre maillons :

1. `convert_lora_to_gguf.py` convertit un LoRA `qwen3_5` (192 tenseurs) —
   **sans aucune installation** : le `torch==2.11.0` épinglé par llama.cpp
   n'est pas nécessaire, `torch 2.5.1` suffit, et `gguf` vient du clone.
2. `ollama create` accepte le GGUF en `ADAPTER` sur une base `qwen3_5`.
3. L'inférence reste valide (`done_reason: stop`, réponses propres).
4. L'adaptateur est **réellement appliqué**, prouvé par mutation : `lora_B ×
   50` transforme la sortie en bruit multilingue. Sans cette mutation, une
   sortie identique à la base serait ambiguë entre « appliqué » et « ignoré en
   silence ».

Le volet loué (`scripts/training/probe_ollama_adapter.sh`) reste à faire — il
tranche ce que le volet local ne peut pas prouver : la VRAM, le débit et le
comportement de l'adaptateur sur la **vraie** base 27B.

**Risque nouveau, identifié pendant le probe : un adaptateur divergent est
totalement silencieux en aval.** Le premier essai du volet local sortait
`0000000000…` puis `@@@@@@…`. Trois suspects, éliminés dans l'ordre : la base
quantifiée (écartée en reconstruisant la base en GGUF F16 depuis les poids
pleins — même charabia), puis l'adaptateur lui-même — coupable. L'adaptateur
public `nex1ff/Qwen3.5-0.8B-finetuned-LoRA-adapters` portait 8 tenseurs
entièrement NaN, tous dans l'attention de la couche 7 (q, k, v, o — matrices A
et B), signature d'un pas d'entraînement divergé sauvegardé tel quel.
`convert_lora_to_gguf.py`, `ollama create` et `ollama run` sortent tous en
**code 0** sur un tel adaptateur, avant de générer du charabia — sans garde,
on paie 25 h de GPU, on publie, on bake l'image, et on accuse Ollama ou la
quantification à sa place.

→ **Garde ajouté** : `scripts/training/check_adapter_sane.py` ouvre
`adapter_model.safetensors` et refuse (code 1, tenseurs nommés) tout NaN/Inf.
Branché après `trainer.save_model()` et avant `push_to_hub()` dans
`scripts/training/train_otaku_qwen38.py`, avant la conversion GGUF dans
`scripts/training/export_otaku_adapter.sh`, et avant la conversion dans
`scripts/training/probe_ollama_adapter_local.sh` lui-même — c'est ce probe qui
a failli condamner Ollama à tort, il porte désormais le contrôle qui l'a sauvé.

**Le jeton Hugging Face : mur levé, mais pas là où le CLI le cherche.**
Vérifié le 2026-08-26 : le `HF_TOKEN` de `.env` résout en compte `MissawB`
avec le rôle `write`. La publication de l'adaptateur n'est plus bloquée —
c'était le mur de juillet, il est tombé.

Mais le CLI `hf` reste authentifié en `svc-n8n` (lecture seule) : son fichier
de jeton date du 1er juillet et n'a pas bougé. Le jeton d'écriture n'existe
que dans `.env`. Conséquence pour le script d'entraînement : il doit lire
`HF_TOKEN` **explicitement** depuis l'environnement et le passer à l'appel de
publication. S'appuyer sur l'authentification par défaut du CLI republierait
l'échec de juillet, sous une forme plus sournoise — un `push_to_hub` qui
échoue en fin d'entraînement, après les 25 h et les 20 à 50 $.

**Le pin Ollama n'est pas validé sur GPU.** `ARG OLLAMA_VERSION=0.32.15` est la
dernière release réelle mais n'a jamais démarré sur le driver 580 de Cloud Run.
Le probe d'adaptateur peut valider les deux d'un coup.

**Le mode d'échec de juillet peut se reproduire.** Assainir le jeu ne prouve
pas que la mémorisation de forme a disparu. C'est précisément ce que la
barrière d'évaluation mesure, et la raison pour laquelle elle est un
composant du design et non une étape de vérification finale.

## Hors périmètre

- Le fine-tune vision de Qwen3.8 (le modèle est multimodal ; on n'entraîne que
  le texte).
- Le GRPO / apprentissage par renforcement mentionné par Unsloth.
- Toute modification du service brain ou de la chaîne vision.
- La demande de hausse de quota GCP — on loue, on ne débloque pas.
