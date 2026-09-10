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

Réentraîner l'expert otaku sur Qwen3.8-27B en **QLoRA sur TRL** (`SFTTrainer` +
PEFT + bitsandbytes, quantification 4-bit NF4), sur une carte louée à l'heure
— une 24 Go est plausible, 40 Go est le choix sûr, voir §1 — et **le servir
comme adaptateur Ollama** plutôt que comme un modèle fusionné.

> **Correction 2026-08-26.** Cette section annonçait « QLoRA via Unsloth », et
> deux chiffres structurants en découlaient : le plancher de 24 Go de VRAM
> (« 40 Go laisse de la marge ») et l'estimation 15-25 h / 20-50 $. Or
> `scripts/training/train_otaku_qwen38.py` n'utilise pas Unsloth : c'est du TRL
> + PEFT + bitsandbytes nu, choix assumé et documenté dans le plan. La spec
> décrivait donc une pile que personne n'allait payer. Les chiffres hérités
> d'Unsloth sont retirés ou marqués **non re-dérivés** ci-dessous — ils ne sont
> pas transposables tels quels : Unsloth annonce ~50 % de VRAM en moins et
> ~1,5× plus vite qu'un montage FA2, avantage que la pile TRL n'a pas.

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

La carte fait 22,0 GiB et le budget actuel en consomme ~19,3 : 16,8 de poids,
**256 Mio** de KV à `num_ctx 4096`, ~1,5 pour le guardrail, ~0,7 de buffers.

> **Correction 2026-08-26.** Cette ligne annonçait 1,0 GiB de KV, chiffre
> *dérivé* (256 KiB/token × 4096) et jamais mesuré. Le KV **mesuré sur L4** à
> `n_ctx 4096` est de **256 Mio**, soit 64 KiB/token — quatre fois moins. Le
> budget reste sous la carte dans les deux cas, mais la marge réelle est de
> ~2,7 GiB et non ~2,0. `deploy/Dockerfile.llm` porte encore la dérivation à
> 1,0 GiB dans son commentaire `num_ctx` : à corriger **avec** l'étape de bake
> du second tag (section 4), pour ne pas toucher ce fichier avant que
> l'adaptateur soit publié.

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

Une carte louée à l'heure. **QLoRA sur TRL** : `SFTTrainer` + PEFT +
bitsandbytes en 4-bit NF4, `gradient_checkpointing`, lot par device de 1
(entraînement **et** évaluation) et accumulation × 32 pour un lot effectif de
32, `max_length=4096`.

> **Correction 2026-08-27 — le plancher de 24 Go désignait une classe de carte
> bien plus large que ce que cette spec supposait.** Elle écartait la L4 au
> motif qu'elle « plafonne à 22,0 GiB, sous le plancher de 24 Go ». C'était une
> confusion d'unités : **24 Go = 22,35 Gio**. Une L4 *est* une carte de 24 Go ;
> `total="22.0 GiB"` est la même quantité exprimée en gibioctets. La
> documentation Unsloth, en écrivant « QLoRA works with 24GB », vise donc aussi
> les RTX 3090 et 4090 — louables autour de 0,25 $/h, soit cinq à huit fois
> moins qu'un A100 40 Go.
>
> Ce que cela ne change pas : le plancher **pour TRL** reste non mesuré.
> Unsloth annonce ~50 % de VRAM en moins que les montages classiques, donc son
> chiffre n'est pas transposable tel quel à la pile retenue. Une carte de 24 Go
> est désormais *plausible* au lieu d'être exclue à tort ; 40 Go reste le choix
> sûr. Le run de fumée tranche.
>
> Le lot d'évaluation est la pointe de consommation, et il était resté au
> défaut de `transformers` (8) alors que l'entraînement tourne à 1 : corrigé le
> 2026-08-26, sans quoi le run serait mort d'un OOM vers l'heure 5, **avant**
> le premier checkpoint.

> **Point de départ : partir du 4-bit déjà quantifié, pas des poids pleins.**
> **Appliqué le 2026-08-27.** La recette chargeait `Qwen/Qwen3.8-27B` et
> quantifiait à la volée — ce qui tirait **~54 Go** de poids bf16 pour n'en
> garder qu'un quart. Elle part maintenant de
> [`unsloth/Qwen3.8-27B-unsloth-bnb-4bit`](https://huggingface.co/unsloth/Qwen3.8-27B-unsloth-bnb-4bit),
> **22,4 Go** — la taille réelle du téléchargement de la base. Le gain n'est pas
> que du temps : il conditionne l'accès aux plateformes dont le stockage est
> contraint.
>
> L'interaction qui rendait ce changement non trivial a été **mesurée, pas
> supposée** (`tests/mlops/test_base_quantization.py` appelle la fonction que
> `from_pretrained` appelle) : quand le checkpoint porte déjà un
> `quantization_config` et qu'on lui passe en plus un `BitsAndBytesConfig`,
> `transformers` **n'échoue pas et ne fusionne pas — il ignore celui qu'on
> passe** et garde celui du checkpoint, avec pour seule trace un
> `warnings.warn` (`transformers/quantizers/auto.py`,
> `merge_quantization_configs`). Continuer à le passer décrirait donc une
> quantification qui ne serait jamais appliquée. `model_init_kwargs` ne le porte
> plus, et la décision se prend sur la config **réelle** du dépôt
> (`scripts/training/base_quantization.py`), pas sur son nom — un dépôt peut
> s'appeler `-4bit` sans l'être.
>
> L'adaptateur ne change pas de forme : `bitsandbytes` remplace `nn.Linear` par
> `bnb.nn.Linear4bit` **sous le même nom**
> (`transformers/integrations/bitsandbytes.py`, `_replace_with_bnb_linear`),
> donc `target_modules` matche à l'identique — la tour langage, jamais les blocs
> vision fusionnés — et les clés de `adapter_model.safetensors` sont les mêmes
> qu'avec les poids pleins.
>
> **Ce qui NE change PAS : le chemin d'export.** `convert_lora_to_gguf.py` lit
> la config et le tokenizer du dépôt passé en `--base` pour mapper les noms de
> tenseurs. Rien n'a prouvé qu'il accepte une config bnb-4bit (elle porte un
> `quantization_config` et des `llm_int8_skip_modules` que cette chaîne ne lui a
> jamais donnés à lire), et le probe local qui a tranché le mécanisme l'a fait
> sur une config de poids **pleins**. `export_otaku_adapter.sh` et
> `probe_ollama_adapter.sh` — le probe **loué** ; le probe local a ses propres
> variables et ne lit jamais celle-ci — gardent donc `Qwen/Qwen3.8-27B`. Ce n'est pas une incohérence à
> aligner : les deux dépôts ont deux rôles distincts, et c'est pour ça que la
> variable d'entraînement s'appelle désormais `TRAIN_BASE_MODEL` — un
> `BASE_MODEL` posé dans l'environnement est **refusé**, pas interprété au
> hasard. Pour aligner un jour les deux, il faudrait d'abord mesurer le
> convertisseur sur la config 4-bit.

> **La plateforme retenue est Hugging Face Jobs, et son environnement est
> éphémère.** Ce n'est pas un détail d'exécution : tout ce qui n'est pas poussé
> sur le Hub disparaît à la fin du job — pas de disque à récupérer, pas de
> `scp` après coup. Le script tourne aussi sur une VM louée (même commande, un
> `uv run` direct), mais la recette de publication doit tenir sur le cas
> éphémère, qui est le plus contraint. Conséquences décrites en §3 : les
> checkpoints partent vers un **dépôt de quarantaine** pendant l'entraînement,
> et le jeu retenu voyage avec eux.

Le script d'entraînement est **versionné dans le dépôt**, sous
`scripts/training/train_otaku_qwen38.py`, pas tapé dans un notebook. C'est ce
qui rend l'entraînement rejouable et la recette auditable ; juillet n'avait
laissé aucune trace reproductible. Il ne rejoint PAS
`scripts/deploy/gcp/`, qui vise Vertex AI — plateforme dont le quota est à
zéro et que ce design n'utilise pas.

> **Durée et coût : mesurés sur le run réel du 2026-09-03.** L'estimation
> d'origine — « 15 à 25 h pour une époque, ~20 à 50 $ » — supposait le gain de
> vitesse d'Unsloth, que cette recette n'utilise pas, et n'avait jamais été
> recalculée sur TRL. Elle l'est maintenant, deux fois, et la seconde mesure
> remplace la première.
>
> **Mesure.** Run réel sur `l40sx1` : il a tourné **7 h 18** avant de mourir
> (panne `trackio`, voir plus bas), soit **~102 s/pas**. Sur les **~1 230 pas**
> d'une époque : **~35 h**, soit **~63 $** sur L40S. La courbe de perte y était
> saine — 4,229 → 2,732 → 1,522 → 0,8416 → 0,6916.
>
> **Ce que ce chiffre remplace.** Le run de fumée du même jour donnait
> ~111 s/pas, mais sur **cinq** pas : les premiers portent la compilation des
> noyaux et le remplissage des caches. Le run réel a franchi cette phase, et
> son débit est donc le bon.
>
> **Ce que ce chiffre doit encore.** 7 h 18 sur ~35 h, c'est **un cinquième**
> du parcours à l'épreuve — pas un régime observé de bout en bout. Les
> évaluations périodiques (`eval_steps=250`) et les poussées de checkpoint
> ajoutent un coût qui n'est pas linéaire dans ce qui a été vu. ~35 h reste
> donc une extrapolation, bien meilleure que la précédente.
>
> **Conséquence opérationnelle.** ~35 h contre le `--timeout` par défaut de
> 40 h (`DEFAULT_TIMEOUT` dans
> `scripts/deploy/huggingface/launch_otaku_training.py`) : ~5 h de marge, soit
> ~12 %. Confortable, à surveiller si le régime établi se révélait plus lent
> que le cinquième mesuré.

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

`trainer.save_model()` écrit l'adaptateur PEFT ; `convert_lora_to_gguf.py` de
llama.cpp le convertit en GGUF. L'artefact est publié sur le Hub sous
`MissawB/`.

L'ordre de `scripts/training/export_otaku_adapter.sh` n'est pas arbitraire :
**résolution de la source de l'adaptateur** (répertoire local, sinon
quarantaine) → garde de santé (`check_adapter_sane.py --trained`) → conversion
GGUF → **enregistrement des deux tags Ollama** (`register_otaku_tag.sh` : le
témoin puis le fine-tune) → **barrière d'évaluation** → **promotion**. La
barrière commande les deux `hf upload` : un NO-GO sort en 1 et rien ne part.

Le script ne suppose plus l'adaptateur en local. Sur HF Jobs l'export tourne
ailleurs que l'entraînement — autre job, ou ce poste — et récupère alors
l'adaptateur (et le jeu retenu) depuis la quarantaine. Il annonce laquelle des
deux sources il a prise : convertir un adaptateur d'un run précédent resté sur
le disque produirait un GGUF qui se convertit, se charge et répond, et la
barrière mesurerait l'autre run.

> **Dépôt de quarantaine, puis promotion après GO. Appliqué le 2026-08-27.**
>
> L'état corrigé ici était le suivant : `train_otaku_qwen38.py` poussait
> l'adaptateur PEFT vers `MissawB/otaku-qwen38-27b-adapter` à la fin de
> l'entraînement, donc avant toute mesure de comportement, et dans le **même
> dépôt** que le GGUF publié plus tard sous condition de GO. « Rien n'est
> publié avant le GO » était vrai du GGUF et du tag servi, **faux de
> l'adaptateur PEFT** — et ce projet a déjà laissé un adaptateur corrompu
> publié sur le Hub pendant des mois, jusqu'à ce que quelqu'un le prenne pour
> un artefact utilisable.
>
> Deux dépôts, désormais, et un seul sens de circulation :
>
> - **Quarantaine** — `MissawB/otaku-qwen38-27b-adapter-quarantine`, dérivé du
>   nom canonique par `scripts/training/hub_repos.py` (une seule source ; le
>   script shell le demande à ce fichier plutôt que de le recopier).
>   L'entraînement y pousse ses checkpoints, y compris avant le garde de santé.
>   Rien n'y est promis : c'est le sens du mot. Sa carte, publiée avec le
>   dépôt et **reposée après chaque `push_to_hub()`** (voir plus bas), dit en
>   première ligne que ce contenu n'a pas passé la barrière et ne doit pas être
>   servi.
> - **Canonique** — `MissawB/otaku-qwen38-27b-adapter`. Le dépôt canonique
>   n'est atteint qu'après un GO de la barrière d'évaluation, par
>   `export_otaku_adapter.sh` et par aucun autre chemin du dépôt. C'est le seul
>   des deux à lire comme un **artefact validé**.
>
> Le garde de santé garde exactement son rôle : il arrête la chaîne, donc il
> protège le dépôt canonique, qui est au bout de cette chaîne. Il ne protège
> pas la quarantaine, et n'a pas à le faire.
>
> **Pourquoi publier pendant l'entraînement, alors ?** Parce que la plateforme
> retenue est **Hugging Face Jobs**, dont l'environnement est **éphémère** :
> tout ce qui n'est pas poussé sur le Hub disparaît à la fin du job (c'est
> écrit dans `scripts/deploy/huggingface/hf_train_qwen35.py`, et c'est pourquoi
> la recette d'origine utilisait `hub_strategy="every_save"`). Sans publication
> intermédiaire, un crash ou un dépassement de `--timeout` à l'heure 20 d'un
> run de ~35 h perdrait les 20 heures.
>
> **Correction 2026-09-03 — la granularité était un pari, et il a été perdu.**
> `save_steps=250` a été accepté sur la foi d'une revue qui chiffrait le
> risque à « ~40 % du run ». Au débit mesuré (~102 s/pas), 250 pas placent le
> **premier** checkpoint à ~7,1 h. Le run réel est mort à **7 h 18** : dépôt de
> quarantaine modifié pour la dernière fois à l'instant du démarrage, trois
> fichiers, 0,6 Mo, **aucun checkpoint**. Sept heures de descente mesurée,
> rien à en montrer. Ce n'était pas de la malchance — toute panne avant la
> huitième heure emportait tout.
>
> `save_steps` vaut désormais **50** (~85 min de perte maximale, ~4 % du
> parcours). Le nombre se dérive d'un **temps**, pas d'un nombre de pas : le
> lien est gardé par `tests/deploy/test_hf_job_stack_pinning.py`, qui
> multiplie `save_steps` par le débit mesuré enregistré dans
> `scripts/deploy/huggingface/job_stack.json` et refuse au-delà de 90 minutes.
>
> **Leçon de fond, au-delà de la sauvegarde.** Le run de fumée fait 5 pas et
> neuf minutes. Il n'atteint donc **aucun régime périodique** : ni le premier
> checkpoint, ni la première synchronisation d'un reporter, ni la première
> poussée de checkpoint vers le Hub. Une répétition qui n'atteint pas le
> régime réel ne répète pas ce régime — c'est ce qui a laissé passer la panne
> `trackio`, qui n'apparaît qu'à la première synchronisation périodique,
> atteinte vers l'heure 7.
>
> **Conséquence appliquée — `--rehearse-checkpoint`.** Une répétition
> n'atteint pas les régimes périodiques en **durant plus longtemps**, elle les
> atteint en **raccourcissant les périodes**. `--smoke` ne peut structurellement
> pas servir ici : `push_to_hub=not SMOKE` désactive la publication. Un second
> mode a donc été ajouté — 2 pas, une sauvegarde à **chaque** pas, **vraie**
> publication dans la **vraie** quarantaine, mêmes `hub_strategy`,
> `hub_always_push`, `hub_model_id` et mêmes droits que le run réel. Seules les
> périodes changent ; un mode qui pousserait ailleurs ne prouverait rien.
>
> Il rend mesurable ce que rien ne mesurait : que la poussée **aboutit**,
> **combien de temps** elle prend, **combien pèse** un checkpoint LoRA, et si
> `last-checkpoint` est **réécrit ou accumulé**. Le point le plus silencieux
> est le deuxième : avec `hub_always_push=True`, le trainer **attend** la
> poussée précédente — une poussée plus longue que la période sérialise le run,
> et le seul symptôme serait un débit qui dérive. Voir
> `scripts/training/checkpoint_rehearsal.py`. La répétition **laisse des
> artefacts** dans la quarantaine, et son rapport final le dit.
>
> **Lacune consignée, non traitée : rien ne REPREND depuis un checkpoint.**
> Aucun code, aucun script, aucun test ne repart de `last-checkpoint` —
> `export_otaku_adapter.sh` fait la promotion, pas la reprise. En l'état, un
> checkpoint est un artefact de **diagnostic**, pas une assurance : si le run
> meurt à l'heure 20, la procédure pour repartir de là n'existe nulle part.
> C'est du code neuf sur un chemin encore jamais exercé ; la question revient
> une fois la poussée prouvée.
>
> **Deux pièges mesurés, pas supposés** (`tests/mlops/test_quarantine_promotion.py`
> les lit dans la source installée de `transformers`) :
>
> 1. `hub_strategy="every_save"` — la valeur d'origine — ne pousse **que** les
>    fichiers de modélisation : `_push_from_checkpoint` appelle `upload_folder`
>    avec `ignore_patterns=["_*", "checkpoint-*"]`. Ni `optimizer.pt`, ni
>    `scheduler.pt`, ni `trainer_state.json`. Reprendre depuis un tel
>    « checkpoint », c'est repartir avec un Adam remis à zéro et un scheduler
>    de LR relancé : une reprise qui a l'air d'en être une. La recette utilise
>    donc `hub_strategy="checkpoint"`.
> 2. `_push_from_checkpoint` **renonce** au push quand le précédent n'est pas
>    terminé et que `hub_always_push` est faux — le défaut. Sur un dossier de
>    plusieurs Go, la quarantaine porterait un état plus vieux que ce que le
>    log laisse croire, sans un mot. `hub_always_push=True`.
>
> **Ce que la quarantaine ne règle pas.** `save_steps=250` reste la granularité
> de la reprise : sur un run d'environ 600 pas, un crash peut coûter jusqu'à
> 40 % de l'époque. La quarantaine borne la perte, elle ne la rend pas
> négligeable. Baisser `save_steps` échange du GPU perdu contre des Go poussés
> et de l'attente (`hub_always_push` bloque) ; l'arbitrage se fera sur le débit
> mesuré aux cent premiers pas, pas ici.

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

**Cette section est l'étape d'APRÈS la publication, et `deploy/Dockerfile.llm`
ne doit pas être touché avant.** Y ajouter dès maintenant l'`ADD` du GGUF
rendrait l'image **inconstructible** tant que l'adaptateur n'existe pas sur le
Hub — le build échouerait sur un 404 à chaque `docker build`, y compris pour
les déploiements qui n'ont rien à voir avec le fine-tune. La séquence est donc,
dans cet ordre strict :

1. entraînement, garde de santé, conversion GGUF ;
2. `scripts/training/register_otaku_tag.sh` enregistre `otaku-qwen3.8:27b`
   **sur la machine louée** (même Modelfile que celui baké ici : `FROM`,
   `ADAPTER`, `num_ctx 4096`, `PARAMETER stop`, `TEMPLATE` ChatML, relu par
   `ollama show --modelfile`). C'est ce tag que la barrière interroge ;
3. verdict GO de la barrière ;
4. publication du GGUF sur le Hub ;
5. **seulement ensuite**, l'`ADD` et le second `ollama create` dans
   `deploy/Dockerfile.llm` — et, dans le même changement, la correction du
   commentaire `num_ctx` qui annonce encore 1,0 GiB de KV au lieu des 256 Mio
   mesurés.

Le nom du tag a **une seule source** : `FINETUNE_TAG` dans
`scripts/training/evaluate_otaku_adapter.py`, dérivé du tag stock lu dans
`deploy/Dockerfile.llm`. Le script d'enregistrement le lui demande
(`--print-finetune-tag`) au lieu de le recopier — un nom recopié diverge au
premier renommage, et la barrière repart interroger un tag que rien ne crée.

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
échoue en fin d'entraînement, après les heures de carte déjà payées.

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
- Le GRPO / apprentissage par renforcement (TRL le propose ; pas ce run-ci).
- Toute modification du service brain ou de la chaîne vision.
- La demande de hausse de quota GCP — on loue, on ne débloque pas.
