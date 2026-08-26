#!/usr/bin/env python3
"""Garde de sante d'un adaptateur PEFT -- avant qu'il n'atteigne quiconque.

Un entrainement qui diverge produit un adaptateur qui se CONVERTIT et se
CHARGE sans la moindre erreur : `convert_lora_to_gguf.py`, `ollama create` et
`ollama run` sortent tous en code 0, puis le modele genere du charabia.
C'est exactement ce qui s'est passe le 2026-08-26 avec l'adaptateur public
nex1ff/Qwen3.5-0.8B-finetuned-LoRA-adapters : 8 tenseurs entierement NaN, tous
dans l'attention de la couche 7 (q, k, v, o -- matrices A et B), signature d'un
pas d'entrainement divergent sauvegarde tel quel. Sans ce garde, l'enquete a
pris une heure -- en la nommant, elle prendrait une minute.

N'ouvre QUE `adapter_model.safetensors` via `safetensors.safe_open` (lecture
mmap, pas de chargement torch/PEFT complet) : aucune dependance lourde,
utilisable meme si `transformers` ne connait pas encore l'architecture de la
base (c'est le cas ici -- voir l'avertissement du repo).

Deux verdicts distincts, delibrement :
  - NaN / Inf dans un tenseur -> ECHEC (code 1). Un pas d'entrainement
    divergent ne se recupere pas ; le tenseur est mathematiquement inutilisable.
  - Tenseur entierement nul -> AVERTISSEMENT seulement. PEFT initialise
    `lora_B` a zero par construction (l'adaptation est neutre a l'init) : un
    `lora_B` nul en fin d'entrainement peut donc etre legitime. Un `lora_A`
    nul est en revanche suspect (l'entree a ete annulee), mais reste un signal
    a lire par un humain, pas un fait a trancher a sa place.

Usage :
    python scripts/training/check_adapter_sane.py <adapter_dir>
    python scripts/training/check_adapter_sane.py <adapter_dir> --file custom_name.safetensors
"""

import argparse
import pathlib
import sys

from safetensors import safe_open


def scan_adapter(
    path: str | pathlib.Path, filename: str = "adapter_model.safetensors"
) -> dict:
    """Ouvre `<path>/<filename>` et classe chaque tenseur.

    Retourne un dict :
        {
            "path": str,                 # fichier reellement ouvert
            "tensor_count": int,
            "nan_tensors": [(name, nan_count, total_count), ...],
            "inf_tensors": [(name, inf_count, total_count), ...],
            "zero_tensors": [(name, total_count, kind), ...],  # kind = "lora_B" | "lora_A" | "autre"
            "lora_b_count": int,         # nombre de tenseurs lora_B trouves
            "lora_b_zero_count": int,    # combien d'entre eux sont entierement nuls
            "all_lora_b_zero": bool,     # lora_b_count > 0 et tous nuls -> adaptateur INERTE
            "sane": bool,                # False si nan_tensors ou inf_tensors non vide
        }

    `all_lora_b_zero` est le fait, pas le verdict : c'est l'appelant qui sait
    si l'adaptateur sort d'une initialisation (auquel cas des `lora_B` nuls
    sont NORMAUX, PEFT les initialise ainsi) ou d'un entrainement (auquel cas
    ils signifient que rien n'a ete appris). Voir l'option `--trained` du CLI.

    Ne charge jamais l'adaptateur en entier en memoire d'un coup : chaque
    tenseur est lu, teste, puis relache avant le suivant.
    """
    adapter_dir = pathlib.Path(path)
    tensor_file = adapter_dir / filename
    if not tensor_file.is_file():
        raise FileNotFoundError(
            f"{tensor_file} introuvable -- ce n'est pas un repertoire d'adaptateur "
            f"PEFT (attendu : {filename} a la racine)."
        )

    nan_tensors: list[tuple[str, int, int]] = []
    inf_tensors: list[tuple[str, int, int]] = []
    zero_tensors: list[tuple[str, int, str]] = []
    tensor_count = 0
    lora_b_count = 0
    lora_b_zero_count = 0

    with safe_open(str(tensor_file), framework="pt") as handle:
        for name in handle.keys():
            tensor_count += 1
            tensor = handle.get_tensor(name)
            total = tensor.numel()
            is_lora_b = name.endswith(".lora_B.weight") or ".lora_B." in name
            lora_b_count += is_lora_b

            nan_count = int(tensor.isnan().sum().item())
            if nan_count:
                nan_tensors.append((name, nan_count, total))

            inf_count = int(tensor.isinf().sum().item())
            if inf_count:
                inf_tensors.append((name, inf_count, total))

            # NaN/Inf priment : un tenseur deja disqualifie n'a pas besoin
            # d'un second diagnostic "tout a zero" (ce n'est de toute facon
            # jamais vrai en presence de NaN/Inf, mais on evite l'appel).
            if (
                not nan_count
                and not inf_count
                and total
                and bool((tensor == 0).all().item())
            ):
                if is_lora_b:
                    kind = "lora_B"
                    lora_b_zero_count += 1
                elif name.endswith(".lora_A.weight") or ".lora_A." in name:
                    kind = "lora_A"
                else:
                    kind = "autre"
                zero_tensors.append((name, total, kind))

    return {
        "path": str(tensor_file),
        "tensor_count": tensor_count,
        "nan_tensors": nan_tensors,
        "inf_tensors": inf_tensors,
        "zero_tensors": zero_tensors,
        "lora_b_count": lora_b_count,
        "lora_b_zero_count": lora_b_zero_count,
        "all_lora_b_zero": lora_b_count > 0 and lora_b_zero_count == lora_b_count,
        "sane": not nan_tensors and not inf_tensors,
    }


INERT_MESSAGE = (
    "TOUS les lora_B sont entierement nuls ({zero}/{total}) : cet adaptateur "
    "n'a RIEN APPRIS. B x A vaut zero partout, donc la sortie est exactement "
    "celle de la base. Sur un adaptateur fraichement initialise c'est l'etat "
    "normal (PEFT initialise lora_B a zero) ; APRES un entrainement, c'est un "
    "entrainement qui n'a pas mordu -- gradients coupes, LoRA non attache aux "
    "bons modules, ou lr nul."
)


def format_report(result: dict, trained: bool = False) -> str:
    lines = [
        f"Adaptateur : {result['path']} ({result['tensor_count']} tenseurs)",
    ]

    if result["nan_tensors"]:
        lines.append(f"NaN trouve dans {len(result['nan_tensors'])} tenseur(s) :")
        for name, nan_count, total in result["nan_tensors"]:
            lines.append(f"  - {name} : {nan_count}/{total} valeurs NaN")

    if result["inf_tensors"]:
        lines.append(f"Inf trouve dans {len(result['inf_tensors'])} tenseur(s) :")
        for name, inf_count, total in result["inf_tensors"]:
            lines.append(f"  - {name} : {inf_count}/{total} valeurs Inf")

    if result["zero_tensors"]:
        lines.append(
            f"AVERTISSEMENT : {len(result['zero_tensors'])} tenseur(s) entierement nul(s) "
            "(pas un echec -- a lire) :"
        )
        for name, total, kind in result["zero_tensors"]:
            if kind == "lora_B":
                note = "PEFT initialise lora_B a zero -- peut etre une adaptation neutre, legitime"
            elif kind == "lora_A":
                note = "lora_A nul est suspect (l'entree de cette couche est annulee) -- a verifier"
            else:
                note = "tenseur nul hors convention lora_A/lora_B -- a verifier"
            lines.append(f"  - {name} : {total}/{total} valeurs nulles ({note})")

    if result["all_lora_b_zero"]:
        message = INERT_MESSAGE.format(
            zero=result["lora_b_zero_count"], total=result["lora_b_count"]
        )
        prefix = "ADAPTATEUR INERTE" if trained else "AVERTISSEMENT"
        lines.append(f"{prefix} : {message}")

    if not result["sane"]:
        lines.append(
            "VERDICT : REJETE -- un pas d'entrainement divergent produit exactement "
            "ce signal (converti et charge sans erreur, puis charabia)."
        )
    elif trained and result["all_lora_b_zero"]:
        lines.append(
            "VERDICT : REJETE -- adaptateur inerte apres entrainement (aucun NaN, "
            "aucun Inf, mais aucun apprentissage non plus)."
        )
    else:
        lines.append("VERDICT : sain (aucun NaN, aucun Inf).")

    return "\n".join(lines)


def verdict_for(result: dict, trained: bool = False) -> bool:
    """`True` si l'adaptateur peut continuer sa route.

    Deux motifs de refus, distincts et nommes separement :
      - NaN/Inf : divergence, toujours refusee ;
      - tous les `lora_B` nuls ET `trained=True` : rien appris. Ce second
        motif n'existe QUE sur un adaptateur post-entrainement -- avant, c'est
        l'initialisation normale de PEFT.
    """
    if not result["sane"]:
        return False
    return not (trained and result["all_lora_b_zero"])


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Refuse tout adaptateur PEFT dont adapter_model.safetensors contient "
            "un tenseur NaN ou Inf. Avertit (sans echouer) sur les tenseurs "
            "entierement nuls."
        )
    )
    parser.add_argument("adapter_dir", help="Repertoire de l'adaptateur PEFT")
    parser.add_argument(
        "--file",
        default="adapter_model.safetensors",
        help="Nom du fichier safetensors a l'interieur de adapter_dir (defaut : adapter_model.safetensors)",
    )
    parser.add_argument(
        "--trained",
        action="store_true",
        help=(
            "L'adaptateur sort d'un entrainement : des lors, TOUS les lora_B "
            "nuls deviennent un ECHEC (rien appris) au lieu d'un avertissement "
            "-- avant entrainement, c'est l'initialisation normale de PEFT."
        ),
    )
    args = parser.parse_args()

    try:
        result = scan_adapter(args.adapter_dir, filename=args.file)
    except FileNotFoundError as exc:
        print(f"ERREUR: {exc}", file=sys.stderr)
        return 1

    print(format_report(result, trained=args.trained))
    return 0 if verdict_for(result, trained=args.trained) else 1


if __name__ == "__main__":
    sys.exit(main())
