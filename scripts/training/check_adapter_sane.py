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
            "sane": bool,                # False si nan_tensors ou inf_tensors non vide
        }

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

    with safe_open(str(tensor_file), framework="pt") as handle:
        for name in handle.keys():
            tensor_count += 1
            tensor = handle.get_tensor(name)
            total = tensor.numel()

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
                if name.endswith(".lora_B.weight") or ".lora_B." in name:
                    kind = "lora_B"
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
        "sane": not nan_tensors and not inf_tensors,
    }


def _format_report(result: dict) -> str:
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

    if result["sane"]:
        lines.append("VERDICT : sain (aucun NaN, aucun Inf).")
    else:
        lines.append(
            "VERDICT : REJETE -- un pas d'entrainement divergent produit exactement "
            "ce signal (converti et charge sans erreur, puis charabia)."
        )

    return "\n".join(lines)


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
    args = parser.parse_args()

    try:
        result = scan_adapter(args.adapter_dir, filename=args.file)
    except FileNotFoundError as exc:
        print(f"ERREUR: {exc}", file=sys.stderr)
        return 1

    print(_format_report(result))
    return 0 if result["sane"] else 1


if __name__ == "__main__":
    sys.exit(main())
