"""Le cadre Modelfile que la barriere et l'image de service partagent.

POURQUOI CE MODULE EXISTE.
`TEMPLATE` et les `PARAMETER stop` ne sont PAS herites par un Modelfile derive :
un `FROM <tag>` seul produit un modele qui genere jusqu'au bout de sa fenetre,
le client abandonne a 90 s avec zero token, et la barriere imputerait ca a
l'adaptateur. Le cadre doit donc etre re-emis des DEUX cotes -- temoin et
fine-tune -- et il doit etre le MEME des deux cotes, sans quoi la barriere
mesure la difference d'encadrement au lieu de mesurer l'adaptateur.

Il vivait dans une fonction shell de `register_otaku_tag.sh`. Le 2026-09-08, la
barriere a du migrer vers un job GPU (ce poste n'a que 8 Go de VRAM pour un
modele de 17,7 Go) et le point d'entree du job est en Python : recopier le
cadre l'aurait fait exister a deux endroits, condamnes a diverger. Un cadre qui
diverge ne casse rien bruyamment -- il decale simplement le verdict.

`num_ctx 4096` n'est pas decoratif non plus : c'est le garde du budget VRAM et
la longueur sur laquelle l'adaptateur a ete entraine, donc exactement ce que
`deploy/Dockerfile.llm` bake.
"""

import argparse
import sys

# 4096, ET C'EST LA MEME VALEUR QUE `deploy/Dockerfile.llm` ET QUE
# `max_length` DE LA RECETTE. Les trois doivent bouger ensemble : entrainer
# au-dela de ce que le service sert apprendrait des longueurs irreproductibles.
NUM_CTX = 4096

# Les marqueurs ChatML de la famille Qwen. `stop` sur les deux : sans eux le
# modele enchaine sur un tour d'utilisateur qu'il s'invente.
STOP_TOKENS = ("<|im_start|>", "<|im_end|>")

CHATML_TEMPLATE = (
    "{{ if .System }}<|im_start|>system\n"
    "{{ .System }}<|im_end|>\n"
    "{{ end }}{{ if .Prompt }}<|im_start|>user\n"
    "{{ .Prompt }}<|im_end|>\n"
    "{{ end }}<|im_start|>assistant\n"
    "{{ .Response }}<|im_end|>\n"
)


def frame() -> str:
    """Le cadre seul, sans `FROM` ni `ADAPTER`. Termine par un saut de ligne."""
    lines = [f"PARAMETER num_ctx {NUM_CTX}"]
    lines += [f'PARAMETER stop "{token}"' for token in STOP_TOKENS]
    lines.append(f'TEMPLATE """{CHATML_TEMPLATE}"""')
    return "\n".join(lines) + "\n"


def stock_modelfile(base_tag: str) -> str:
    """Le TEMOIN : la base recreee avec le cadre de l'image, et RIEN d'autre.

    Recree en place (`FROM <base>` puis `ollama create <base>`), comme le
    Dockerfile : c'est le motif deja prouve en production. Il ne doit porter
    aucun `ADAPTER` -- un temoin adapte rendrait « zero divergence » et la
    barriere conclurait a un fine-tune inerte alors que les deux cotes le
    seraient.
    """
    return f"FROM {base_tag}\n" + frame()


def finetune_modelfile(base_tag: str, adapter_path: str) -> str:
    """Le FINE-TUNE : le temoin PLUS une ligne, rien d'autre.

    Toute la valeur du temoin tient dans ce « rien d'autre ».
    """
    return f"FROM {base_tag}\nADAPTER {adapter_path}\n" + frame()


def missing_markers(effective: str, expect_adapter: bool) -> list:
    """Ce qui MANQUE dans un Modelfile relu par `ollama show --modelfile`.

    On relit ce qui a ete ENREGISTRE, pas ce qu'on croit avoir ecrit :
    `ollama create` sort en 0 sur un Modelfile dont une erreur de quoting a
    avale le TEMPLATE, et un tag sans ADAPTER sert la base nue sous un autre
    nom -- ce que la barriere ne lirait que comme « zero divergence ».
    """
    problems = []
    for marker in (f"num_ctx {NUM_CTX}", "PARAMETER stop", "TEMPLATE", "im_end"):
        if marker not in effective:
            problems.append(f"marqueur absent du Modelfile enregistre : {marker}")
    has_adapter = "ADAPTER" in effective
    if expect_adapter and not has_adapter:
        problems.append(
            "le tag fine-tune ne porte AUCUN ADAPTER : il sert la base nue "
            "sous un autre nom, et la barriere ne lirait ca que comme « zero "
            "divergence »."
        )
    if not expect_adapter and has_adapter:
        problems.append(
            "le tag TEMOIN porte un ADAPTER : la barriere comparerait deux "
            "modeles adaptes et son verdict ne voudrait rien dire."
        )
    return problems


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--frame", action="store_true", help="le cadre seul")
    parser.add_argument("--stock", metavar="BASE_TAG")
    parser.add_argument("--finetune", nargs=2, metavar=("BASE_TAG", "ADAPTER"))
    args = parser.parse_args(argv)
    if args.frame:
        sys.stdout.write(frame())
        return 0
    if args.stock:
        sys.stdout.write(stock_modelfile(args.stock))
        return 0
    if args.finetune:
        sys.stdout.write(finetune_modelfile(*args.finetune))
        return 0
    parser.error("choisir --frame, --stock ou --finetune")
    return 2


if __name__ == "__main__":
    sys.exit(main())
