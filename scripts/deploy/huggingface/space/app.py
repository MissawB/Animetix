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

# VERBATIM depuis scripts/training/train_otaku_qwen38.py. L'adaptateur n'a jamais
# vu d'autre invite systeme, et la barriere a interroge chaque question avec la
# sienne : changer un mot ici mesurerait un regime que le modele ne connait pas.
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

    Reprend la logique de `scripts/training/base_quantization.py` :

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


def _stream(messages, with_adapter):
    """Genere une reponse token par token, avec ou sans les couches LoRA."""
    prompt = tokenizer.apply_chat_template(
        messages,
        add_generation_prompt=True,
        tokenize=False,
        # Le gabarit pre-remplit alors `<think>\n\n</think>` : le modele repond
        # directement. C'est le regime de l'entrainement (aucune trace de
        # raisonnement dans le corpus) et celui de la barriere. Laisser le
        # raisonnement actif consommerait tout le budget de tokens en reflexion.
        enable_thinking=False,
    )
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


@spaces.GPU(duration=_duration)
def answer(question, language, compare):
    question = (question or "").strip()
    if not question:
        raise gr.Error("Pose une question d'abord.")
    messages = [
        {"role": "system", "content": SYSTEMS.get(language, SYSTEM_FR)},
        {"role": "user", "content": question},
    ]

    tuned = ""
    for tuned in _stream(messages, with_adapter=True):
        yield tuned, ""
    if not compare:
        return
    for plain in _stream(messages, with_adapter=False):
        yield tuned, plain


INTRO = """# 🎌 Otaku expert — Qwen3.8-27B

Adaptateur QLoRA entraîné sur la culture otaku, manga et anime, en français et
en anglais. Le modèle servi ici est **exactement** celui qui a passé la barrière
d'évaluation : [`MissawB/otaku-qwen38-27b-adapter`](https://huggingface.co/MissawB/otaku-qwen38-27b-adapter).

Sur 120 questions retenues à l'écart de l'entraînement, il restitue **0,431** du
contenu des réponses de référence (rappel pondéré par IDF) contre **0,331** pour
la base — 72 victoires, 33 défaites, 15 égalités, *p* = 0,0002. Cochez
« comparer » pour voir cet écart sur votre propre question.
"""

with gr.Blocks(title="Otaku expert — Qwen3.8-27B") as demo:
    gr.Markdown(INTRO)

    with gr.Row():
        question = gr.Textbox(
            label="Question",
            placeholder="Qui est Fremy Speeddraw ?",
            lines=3,
            scale=3,
        )
        with gr.Column(scale=1):
            language = gr.Radio(
                ["Français", "English"],
                value="Français",
                label="Langue",
                info="Choisit l'invite système utilisée à l'entraînement.",
            )
            compare = gr.Checkbox(
                value=False,
                label="Comparer avec la base",
                info="Demande 65 s de GPU au lieu de 40 s.",
            )
    submit = gr.Button("Demander", variant="primary")

    # Titres portes par des Markdown a part, et non par `label=` : un
    # `gr.Markdown` a `container=False`, donc son label n'est jamais rendu --
    # les deux reponses seraient arrivees cote a cote sans rien dire laquelle
    # vient de quel modele.
    with gr.Row():
        with gr.Column():
            gr.Markdown("### 🎌 Fine-tune otaku")
            tuned_out = gr.Markdown()
        with gr.Column(visible=False) as plain_panel:
            gr.Markdown("### ⚪ Base Qwen3.8-27B, sans l'adaptateur")
            plain_out = gr.Markdown()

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
        # Le cache d'exemples s'exécute sur le GPU, donc sur le quota de celui
        # qui clique. Un exemple mis en cache une fois ne prouverait rien sur
        # l'état actuel du modèle : on le laisse tourner pour de vrai.
        cache_examples=False,
    )

    compare.change(
        lambda shown: gr.update(visible=shown), inputs=compare, outputs=plain_panel
    )
    # Un seul point d'entree publie : sans `api_name`, les deux declencheurs
    # exposaient `/answer` ET `/answer_1`, dont le second est un doublon que
    # personne ne saurait choisir.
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

# `disable_adapter()` bascule un etat porte par le modele lui-meme. Serialiser
# les requetes garantit qu'une comparaison en cours ne peut pas eteindre les
# couches LoRA sous les pieds d'un autre visiteur. Le GPU est de toute facon
# servi un slot a la fois : la file ne coute rien de plus.
demo.queue(default_concurrency_limit=1)

if __name__ == "__main__":
    demo.launch()
