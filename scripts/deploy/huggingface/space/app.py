"""Otaku expert -- Qwen3.8-27B + adaptateur LoRA, sur ZeroGPU.

Ce Space sert EXACTEMENT ce qui a passe la barriere d'evaluation :
`MissawB/otaku-qwen38-27b-adapter` pose sur la base 4-bit sur laquelle il a ete
entraine. Rien n'est re-entraine, rien n'est fusionne, rien n'est requantifie.

DEUX MODELES, UN SEUL CHARGEMENT. La case "comparer" ne charge pas un second
modele : elle utilise `PeftModel.disable_adapter()`, qui neutralise les couches
LoRA le temps d'une generation. C'est le meme calcul, aux memes poids de base,
avec et sans l'adaptateur -- donc la comparaison ne coute ni VRAM ni second
telechargement, et elle ne peut pas comparer deux choses differentes par
accident.
"""

import contextlib
import os
import threading

import gradio as gr
import spaces
import torch
from peft import PeftModel
from transformers import (
    AutoConfig,
    AutoModelForImageTextToText,
    AutoTokenizer,
    BitsAndBytesConfig,
    TextIteratorStreamer,
)

BASE_MODEL = os.environ.get("BASE_MODEL", "unsloth/Qwen3.8-27B-unsloth-bnb-4bit")
ADAPTER_MODEL = os.environ.get("ADAPTER_MODEL", "MissawB/otaku-qwen38-27b-adapter")
# La barriere a mesure a 200 tokens. 256 laisse un peu d'air sans faire deriver
# la generation au-dela de la reservation GPU demandee plus bas.
MAX_NEW_TOKENS = int(os.environ.get("MAX_NEW_TOKENS", "256"))

# VERBATIM depuis le script d'entrainement de l'adaptateur. Il n'a jamais vu
# d'autre invite systeme, et la barriere a interroge chaque question avec la
# sienne : changer un mot ici -- le nom du persona compris -- mesurerait un
# regime que le modele ne connait pas.
SYSTEM_FR = (
    "Tu es Animetix, un expert absolu de la culture otaku, des mangas et des "
    "anime japonais. Tu reponds de maniere tres complete et precise en francais."
)
SYSTEM_EN = (
    "You are Animetix, an absolute expert in otaku culture, Japanese manga and "
    "anime. You answer in a very comprehensive and precise manner in English."
)
SYSTEMS = {"Français": SYSTEM_FR, "English": SYSTEM_EN}


def _load_kwargs(config):
    """Comment charger CE point de depart, selon qu'il est deja quantifie.

    Reprend la logique du chargement fait a l'entrainement :

    - Point de depart deja quantifie (le defaut, unsloth bnb-4bit) : passer un
      `BitsAndBytesConfig` ne ferait rien du tout -- `merge_quantization_configs`
      l'ignore. En revanche le checkpoint annonce `bnb_4bit_compute_dtype:
      float16` alors que Qwen3.8-27B est nativement bfloat16, et c'est cette
      declaration qui decide du dtype des matmuls. On la CORRIGE sur place, puis
      on repasse la config corrigee au chargement -- sans quoi la correction
      n'atteint jamais le modele.
    - Point de depart non quantifie (bascule par la variable BASE_MODEL) : la
      quantification NF4 se fait a la volee, et un 27B bf16 ne tiendrait pas sur
      la demi-carte ZeroGPU de toute facon.
    """
    kwargs = {
        "dtype": torch.bfloat16,
        "device_map": "cuda",
        "trust_remote_code": True,
    }
    declared = getattr(config, "quantization_config", None)
    if declared is None:
        kwargs["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=torch.bfloat16,
        )
        return kwargs

    if isinstance(declared, dict):
        declared["bnb_4bit_compute_dtype"] = "bfloat16"
    else:
        declared.bnb_4bit_compute_dtype = torch.bfloat16
    kwargs["config"] = config
    return kwargs


print(f"[app] base={BASE_MODEL} adapter={ADAPTER_MODEL}", flush=True)

# AutoTokenizer et NON AutoProcessor : la base est multimodale, et AutoProcessor
# instancie Qwen3VLVideoProcessor, qui exige torchvision. Ce Space est purement
# textuel, donc il n'a besoin ni de l'un ni de l'autre -- et epingler torchvision
# sur un Space reinstalle un torch qui peut ne pas porter les noyaux sm_120 du
# backend Blackwell.
tokenizer = AutoTokenizer.from_pretrained(BASE_MODEL, trust_remote_code=True)

_config = AutoConfig.from_pretrained(BASE_MODEL, trust_remote_code=True)
# Chargement au niveau du module, `device_map="cuda"` compris : sur ZeroGPU c'est
# ce qui enregistre les poids aupres de l'ordonnanceur, qui les ecrit sur disque
# puis les diffuse en VRAM au moment de la requete. Charger paresseusement dans
# la fonction decoree ferait payer 22 Go de mise en place au premier visiteur, a
# l'interieur de son quota.
_base = AutoModelForImageTextToText.from_pretrained(BASE_MODEL, **_load_kwargs(_config))

# `torch_device="cpu"` N'EST PAS UNE PRECAUTION, c'est obligatoire ici.
# Sans lui, peft appelle `infer_device()`, qui repond "cuda" parce que `spaces`
# a monkey-patche `torch.cuda.is_available()` -- puis passe ce "cuda" a
# `safetensors.torch.load_file`, qui alloue DIRECTEMENT sur le peripherique au
# lieu de passer par un `.to()` que le patch saurait rediriger. Mesure sur ce
# Space le 2026-09-09 : `RuntimeError: No CUDA GPUs are available`, leve depuis
# `spaces/zero/torch/patching.py`. Les poids LoRA arrivent donc en RAM, et ce
# sont les couches deja construites sur la base qui les recoivent.
model = PeftModel.from_pretrained(_base, ADAPTER_MODEL, torch_device="cpu")
model.eval()


def _adapter_is_live(peft_model):
    """L'adaptateur a-t-il REELLEMENT ete charge, ou seulement injecte ?

    `lora_B` est initialise a zero exactement : tant qu'il l'est, les couches
    LoRA calculent l'identite et le modele repond comme la base. Un adaptateur
    entraine a forcement des `lora_B` non nuls. Sans cette lecture, un
    chargement silencieusement vide -- cle non appariee, fichier absent,
    peripherique inattendu -- donnerait un Space qui sert la base en annoncant
    le fine-tune, et rien dans l'interface ne le dirait.
    """
    for name, parameter in peft_model.named_parameters():
        if "lora_B" in name and float(parameter.detach().abs().max()) > 0.0:
            return name
    return None


_live = _adapter_is_live(model)
if _live is None:
    raise SystemExit(
        "REFUS DE DEMARRER : tous les `lora_B` valent zero, donc l'adaptateur "
        f"{ADAPTER_MODEL} n'a pas ete charge. Ce Space servirait la base en "
        "pretendant servir le fine-tune."
    )
print(f"[app] modele pret, adaptateur actif (temoin : {_live})", flush=True)


def build_messages(question, language):
    """Les deux tours envoyes au modele, pour UNE question.

    Extrait de `answer()` pour que la bulle qui affiche le prompt et la
    generation qui l'utilise partent du meme endroit. Une bulle qui composerait
    son propre message afficherait une invite plausible et fausse -- le mode
    d'echec le plus couteux ici, puisque tout l'interet de la bulle est qu'on
    puisse la croire.
    """
    return [
        {"role": "system", "content": SYSTEMS.get(language, SYSTEM_FR)},
        {"role": "user", "content": (question or "").strip()},
    ]


def build_prompt(messages):
    """La chaine EXACTE que le modele recoit, gabarit de conversation applique.

    SOURCE UNIQUE, et c'est le point : `_stream` l'appelle pour generer, la
    bulle de l'interface l'appelle pour afficher. Deux appels separes a
    `apply_chat_template` deriveraient au premier changement d'option, et la
    bulle montrerait alors un prompt que personne n'envoie.
    """
    return tokenizer.apply_chat_template(
        messages,
        add_generation_prompt=True,
        tokenize=False,
        # Le gabarit pre-remplit alors `<think>\n\n</think>` : le modele repond
        # directement. C'est le regime de l'entrainement (aucune trace de
        # raisonnement dans le corpus) et celui de la barriere. Laisser le
        # raisonnement actif consommerait tout le budget de tokens en reflexion.
        enable_thinking=False,
    )


def _stream(messages, with_adapter):
    """Genere une reponse token par token, avec ou sans les couches LoRA."""
    prompt = build_prompt(messages)
    inputs = tokenizer(prompt, return_tensors="pt").to(model.device)
    streamer = TextIteratorStreamer(
        tokenizer, skip_prompt=True, skip_special_tokens=True
    )
    # Local, jamais global : les handlers ZeroGPU tournent en parallele et un
    # dictionnaire de module serait partage entre deux visiteurs.
    failure = {}

    def run():
        guard = contextlib.nullcontext() if with_adapter else model.disable_adapter()
        try:
            with guard, torch.inference_mode():
                model.generate(
                    **inputs,
                    streamer=streamer,
                    max_new_tokens=MAX_NEW_TOKENS,
                    # Glouton : la barriere a mesure a temperature 0. Deux
                    # reponses a la meme question sont donc identiques, et la
                    # comparaison base/fine-tune ne mesure pas du hasard.
                    do_sample=False,
                )
        except BaseException as exc:  # noqa: BLE001
            failure["error"] = exc
            # Sans ceci le streamer n'emet jamais sa sentinelle et la boucle
            # ci-dessous attend indefiniment : l'utilisateur voit une page qui
            # tourne, et rien dans les logs ne l'explique.
            streamer.end()

    worker = threading.Thread(target=run)
    worker.start()
    text = ""
    for chunk in streamer:
        text += chunk
        yield text
    worker.join()
    if "error" in failure:
        raise gr.Error(f"La generation a echoue : {failure['error']}")


def _duration(question, language, compare):
    """Reservation GPU demandee, en secondes.

    Le quota est pre-verifie contre la duree DEMANDEE, pas contre le temps
    reellement passe : surestimer, c'est refuser le Space a un visiteur dont le
    reste de quota aurait pourtant suffi -- et reculer dans la file, qui donne
    la priorite aux demandes courtes.

    MESURE sur ce Space le 2026-09-09, via gradio_client : une generation de
    256 tokens prend 6 a 15 s, et le demarrage a froid d'un worker (17 Go
    diffuses du disque vers la VRAM) environ 10 s. Le pire cas raisonnable est
    donc ~25 s seul et ~40 s en comparaison ; on demande davantage pour couvrir
    une question qui va au bout du budget de tokens, pas dix fois plus.
    """
    return 65 if compare else 40


def prompt_preview(question, language):
    """Le prompt exact, pour la bulle de l'interface.

    PAS de `@spaces.GPU` : composer une chaine de caracteres n'a aucune raison
    de reserver un slot GPU, et le quota d'un visiteur se compte en minutes.
    La bulle se remplit donc instantanement, avant meme que la generation ne
    commence -- et elle se remplit AUSSI quand le quota est epuise, ce qui est
    precisement le moment ou l'on veut pouvoir verifier ce qui est envoye.
    """
    question = (question or "").strip()
    if not question:
        return PROMPT_PLACEHOLDER
    return build_prompt(build_messages(question, language))


@spaces.GPU(duration=_duration)
def answer(question, language, compare):
    question = (question or "").strip()
    if not question:
        raise gr.Error("Pose une question d'abord.")
    messages = build_messages(question, language)

    tuned = ""
    for tuned in _stream(messages, with_adapter=True):
        yield tuned, ""
    if not compare:
        return
    for plain in _stream(messages, with_adapter=False):
        yield tuned, plain


THEME = gr.themes.Soft(
    primary_hue=gr.themes.colors.violet,
    secondary_hue=gr.themes.colors.pink,
    neutral_hue=gr.themes.colors.slate,
    font=(gr.themes.GoogleFont("Inter"), "system-ui", "sans-serif"),
    radius_size=gr.themes.sizes.radius_lg,
)

CSS = """
.gradio-container { max-width: 1080px !important; }

.hero {
  border-radius: 18px;
  padding: 26px 30px 24px;
  background: linear-gradient(135deg, var(--primary-500), var(--secondary-500));
  color: #fff;
}
.hero h1 { margin: 0 0 8px; font-size: 1.85rem; letter-spacing: -0.02em; }
.hero p { margin: 0; line-height: 1.55; opacity: 0.94; max-width: 62ch; }
.hero a { color: #fff; text-decoration: underline; text-underline-offset: 2px; }
.hero-note {
  margin: 16px 0 0 !important;
  font-size: 0.88rem;
  opacity: 0.95;
}
.stats { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 12px; }
.stat {
  background: rgba(255, 255, 255, 0.15);
  border: 1px solid rgba(255, 255, 255, 0.3);
  border-radius: 12px;
  padding: 10px 14px;
  /* Les trois cartes portent des phrases, plus des nombres nus : sans base
     souple et largeur minimale, la troisieme tombe seule sur une ligne et le
     bandeau perd sa lecture en trois temps. */
  flex: 1 1 260px;
  min-width: 240px;
}
/* `> b` et pas `b` : les libelles contiennent eux-memes du gras, qui ne doit
   pas devenir un bloc de 1,2 rem au milieu d'une phrase. */
.stat > b { display: block; font-size: 1.25rem; line-height: 1.3; margin: 3px 0; }
.stat > b .vs { font-size: 0.8rem; font-weight: 400; opacity: 0.8; }
.stat > span { display: block; font-size: 0.76rem; opacity: 0.92; }
.stat .stat-set {
  font-size: 0.72rem;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  opacity: 0.85;
}
/* Le sens du resultat se lit avant le chiffre : vert quand le fine-tune gagne,
   ambre quand il perd. La couleur ne porte pas l'information seule -- chaque
   carte dit en toutes lettres qui gagne. */
.stat.win { border-left: 4px solid #86efac; }
.stat.loss { border-left: 4px solid #fcd34d; }

.answer-head {
  font-weight: 600;
  font-size: 0.95rem;
  margin: 2px 0 8px;
  color: var(--body-text-color-subdued);
}
.answer-card {
  border: 1px solid var(--border-color-primary);
  border-radius: 14px;
  padding: 16px 18px;
  background: var(--background-fill-secondary);
}
.answer-card.tuned { border-left: 4px solid var(--primary-500); }
.answer-card.plain { border-left: 4px solid var(--neutral-400); }
.answer-card .waiting { color: var(--body-text-color-subdued); font-style: italic; }

.footnote { font-size: 0.82rem; color: var(--body-text-color-subdued); }
"""

HERO = """
<div class="hero">
  <h1>🎌 Otaku expert — Qwen3.8-27B</h1>
  <p>Adaptateur QLoRA entraîné sur la culture otaku, le manga et l'anime, en
  français et en anglais. Cochez <b>comparer</b> et la même question part deux
  fois : une fois avec l'adaptateur, une fois sans — mêmes poids de base, seules
  les couches LoRA changent.</p>
  <p class="hero-note"><b>Le résultat dépend du jeu de test, et les deux sont
  affichés ici.</b> Un seul chiffre donnerait une fausse assurance.</p>
  <div class="stats">
    <div class="stat win">
      <span class="stat-set">Jeu retenu — références du <b>même générateur</b>
      que l'entraînement, 120 questions</span>
      <b>0,431 <span class="vs">contre</span> 0,331</b>
      <span>rappel IDF : fine-tune / base · p = 0,0002 · le fine-tune gagne</span>
    </div>
    <div class="stat loss">
      <span class="stat-set">Jeu indépendant — <b>écrit sans rapport</b> avec
      le corpus, 77 questions</span>
      <b>0,340 <span class="vs">contre</span> 0,471</b>
      <span>rappel IDF : fine-tune / base · p &lt; 0,0001 · <b>la base gagne</b></span>
    </div>
    <div class="stat">
      <span class="stat-set">Ce que le fine-tune gagne dans les deux cas</span>
      <b>194 <span class="vs">contre</span> 725</b>
      <span>caractères par réponse · 2,2 phrases contre 7,0 · ni gras ni listes</span>
    </div>
  </div>
</div>
"""

WAITING = "<span class='waiting'>La réponse apparaîtra ici.</span>"

PROMPT_PLACEHOLDER = (
    "Posez une question : le prompt complet, tel qu'il part vers le modèle,\n"
    "s'affichera ici — invite système, gabarit de conversation et tout."
)

PROMPT_NOTE = """
**Les deux modèles reçoivent ce texte, à l'identique.** Ce n'est pas une
reformulation lisible de la question : c'est la chaîne exacte, gabarit de
conversation Qwen appliqué, balises spéciales comprises. La seule différence
entre les deux colonnes ci-dessus est l'activation des couches LoRA — pas un
mot du prompt ne change.

Deux détails qui se voient ici et nulle part ailleurs : l'**invite système** est
celle de l'entraînement, mot pour mot — **y compris le nom sous lequel le
modèle se présente**, qui est le persona du corpus d'entraînement et rien
d'autre ; la changer mesurerait un régime que l'adaptateur n'a jamais vu. Et
le bloc `<think></think>` est **pré-rempli vide** — le modèle répond
directement, sans dépenser son budget de jetons en raisonnement.
"""

CAVEATS = """
**Le gain est réel et mesuré hors entraînement — mais il n'est pas ce qu'on
croit.**

- Les réponses de référence viennent du **même générateur** que le corpus
  d'entraînement. En restituer le contenu, c'est aussi en restituer la
  **forme** : vous verrez l'adaptateur répondre court et remplir des gabarits,
  ponctuation doublée comprise.
- Posée en anglais, une question peut recevoir une charpente anglaise remplie de
  contenu français. C'est un défaut du jeu de données, appris fidèlement.
- La base, elle, répond long et invente avec aplomb.
- Sur « Qui est le héros de Chainsaw Man ? », l'adaptateur **énumère** des
  personnages au lieu de nommer le héros ; la base répond mieux à celle-là.

**Sur un jeu écrit indépendamment, l'adaptateur perd — et nettement.**
Mesure du 2026-09-09 sur un jeu de 77 questions écrites à la main, sans
rapport avec le corpus d'entraînement : rappel IDF **0,340 pour l'adaptateur
contre 0,471 pour la base**, 55 défaites contre 15 victoires, *p* < 0,0001. La
base gagne ou fait jeu égal sur les cinq types de questions. Le 0,431 affiché
plus haut reste vrai, mais il mesure la capacité à **reproduire la distribution
d'entraînement**, pas à répondre juste à la question de quelqu'un d'autre.

Deux choses en ressortent, toutes deux vérifiables ci-dessus :

- Ce que l'adaptateur gagne de façon fiable, c'est le **registre** : 194
  caractères contre 725, 2,2 phrases contre 7,0, ni gras ni listes là où la base
  en met dans 97 % et 84 % des cas.
- Le **gabarit n'est pas de son côté**. C'est la base qui ouvre une réponse sur
  deux par la même formule (0,500 contre 0,108) — l'inverse de ce qu'on
  attendait.

Aucune corruption détectée sur les 77 réponses, des deux côtés.
"""

DETAILS = """
Rappel IDF sur le **jeu indépendant** (77 questions, 2026-09-09), par type de
question. *p* : test des signes sur les paires gagnées / perdues.

| type de question | n | base | fine-tune | *p* |
|---|---:|---:|---:|---:|
| graph (relations : studios, auteurs, doubleurs) | 20 | **0,471** | 0,329 | 0,0118 |
| negative (prémisse fausse à refuser) | 18 | **0,556** | 0,383 | 0,0018 |
| cross-media (adaptations, éditeurs) | 15 | 0,521 | 0,504 | 1,0000 |
| thematic (thèmes, tropes) | 14 | **0,484** | 0,287 | 0,0225 |
| visual (apparence des personnages) | 10 | 0,221 | 0,111 | 0,1094 |

La base gagne ou fait jeu égal sur les cinq types : la perte est homogène,
aucune catégorie ne sauve le fine-tune.

| justesse factuelle | base | fine-tune |
|---|---:|---:|
| entités attendues couvertes (65 q.) | **0,564** | 0,473 |
| prémisse fausse refusée (18 q.) | **0,833** | 0,722 |

| forme (plafond de 200 jetons, identique des deux côtés) | base | fine-tune |
|---|---:|---:|
| longueur moyenne | 725 car. | **194 car.** |
| phrases par réponse | 7,0 | **2,2** |
| réponses avec du gras | 97 % | 5 % |
| réponses avec une liste | 84 % | 1 % |
| ouverture partagée avec une autre réponse | 50 % | 11 % |
| réponses corrompues | 0/77 | 0/77 |

La brièveté dépend du plafond : avec un plafond plus haut, le fine-tune a
rendu 1 407 caractères avec des titres markdown sur « Qui est Fremy
Speeddraw ? ». Ce n'est pas un registre appris, c'est ce qu'il fait **sous ce
plafond-là**.
"""

FOOTER = """<span class="footnote">
Adaptateur <a href="https://huggingface.co/MissawB/otaku-qwen38-27b-adapter">MissawB/otaku-qwen38-27b-adapter</a>
· base <a href="https://huggingface.co/unsloth/Qwen3.8-27B-unsloth-bnb-4bit">Qwen3.8-27B en 4-bit</a>
· décodage glouton, 256 tokens · une réponse réserve 40 s de GPU, une comparaison 65 s.
</span>"""


with gr.Blocks(title="Otaku expert — Qwen3.8-27B") as demo:
    gr.HTML(HERO)

    with gr.Group():
        question = gr.Textbox(
            label="Votre question",
            placeholder="Qui est Fremy Speeddraw ?",
            lines=3,
            autofocus=True,
        )
        with gr.Row():
            language = gr.Radio(
                ["Français", "English"],
                value="Français",
                label="Langue",
                info="Choisit l'invite système utilisée à l'entraînement.",
                scale=2,
            )
            compare = gr.Checkbox(
                value=False,
                label="Comparer avec la base",
                info="Réserve 65 s de GPU au lieu de 40 s.",
                scale=1,
            )

    with gr.Row():
        submit = gr.Button("Demander", variant="primary", scale=3)
        clear = gr.ClearButton(value="Effacer", scale=1)

    with gr.Row():
        with gr.Column():
            gr.HTML("<div class='answer-head'>🎌 Fine-tune otaku</div>")
            tuned_out = gr.Markdown(
                WAITING,
                elem_classes=["answer-card", "tuned"],
                container=False,
                min_height=150,
            )
        with gr.Column(visible=False) as plain_panel:
            gr.HTML("<div class='answer-head'>⚪ Base, sans l'adaptateur</div>")
            plain_out = gr.Markdown(
                WAITING,
                elem_classes=["answer-card", "plain"],
                container=False,
                min_height=150,
            )

    # Placee JUSTE SOUS les reponses, et pas en bas de page avec les mises en
    # garde : ce qu'on a envoye est la premiere chose qu'on veut verifier quand
    # une reponse surprend.
    with gr.Accordion("🔍 Le prompt exact envoyé aux deux modèles", open=False):
        gr.Markdown(PROMPT_NOTE)
        prompt_box = gr.Code(
            value=PROMPT_PLACEHOLDER,
            label="Chaîne envoyée, gabarit de conversation appliqué",
            interactive=False,
            lines=14,
        )

    clear.add([question, tuned_out, plain_out])

    gr.Examples(
        examples=[
            ["Qui est Fremy Speeddraw ?", "Français", False],
            ["Qu'est-ce que le studio Trigger a réalisé ?", "Français", True],
            ["Who is the hero of Chainsaw Man?", "English", False],
            [
                "Explain what isekai means and where the genre comes from.",
                "English",
                True,
            ],
        ],
        inputs=[question, language, compare],
        label="Exemples",
        cache_examples=False,
    )

    with gr.Accordion("Ce que ces chiffres ne prouvent pas", open=False):
        gr.Markdown(CAVEATS)

    with gr.Accordion("📊 Mesures par type de question", open=False):
        gr.Markdown(DETAILS)

    gr.HTML(FOOTER)

    compare.change(
        lambda shown: gr.update(visible=shown), inputs=compare, outputs=plain_panel
    )
    submit.click(
        answer,
        inputs=[question, language, compare],
        outputs=[tuned_out, plain_out],
        api_name="answer",
    )
    question.submit(
        answer,
        inputs=[question, language, compare],
        outputs=[tuned_out, plain_out],
        api_name=False,
    )
    # La bulle se remplit sur les MEMES declencheurs que la generation, par un
    # handler SEPARE. Deux raisons, et aucune n'est cosmetique :
    #
    # 1. `prompt_preview` ne porte pas `@spaces.GPU`. La bulle s'affiche donc
    #    instantanement, sans reserver de slot -- et elle s'affiche encore
    #    quand le quota du visiteur est epuise, ce qui est justement le moment
    #    ou l'on veut pouvoir verifier ce qui part.
    # 2. Ajouter une sortie a `answer` aurait change la signature de l'endpoint
    #    `/answer`, dont depend le harnais de mesure du gold set.
    #
    # `language.change` est du lot : changer de langue change l'invite systeme,
    # donc le prompt affiche doit suivre sans qu'on repose la question.
    for trigger in (submit.click, question.submit, language.change):
        trigger(
            prompt_preview,
            inputs=[question, language],
            outputs=prompt_box,
            api_name=False,
        )

# `disable_adapter()` bascule un etat porte par le modele lui-meme. Serialiser
# les requetes garantit qu'une comparaison en cours ne peut pas eteindre les
# couches LoRA sous les pieds d'un autre visiteur. Le GPU est de toute facon
# servi un slot a la fois : la file ne coute rien de plus.
demo.queue(default_concurrency_limit=1)

if __name__ == "__main__":
    # `theme` et `css` se passent a launch(), PAS au constructeur Blocks : en
    # Gradio 6 ils y ont ete deplaces, et les laisser sur Blocks() ne leve
    # qu'un UserWarning -- le Space serait servi sans thema ni feuille de style,
    # sans la moindre erreur. Mesure sur gradio 6.11 : `theme_hash` absent de la
    # configuration tant qu'ils ne sont pas sur launch(). Un Space Gradio est
    # execute par `python app.py`, donc cette branche est bien celle qui sert.
    demo.launch(theme=THEME, css=CSS)
