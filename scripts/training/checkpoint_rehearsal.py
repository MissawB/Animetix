"""La repetition du chemin de sauvegarde vers le Hub, avec des periodes courtes.

POURQUOI CE MODULE EXISTE.
Au 2026-09-03, apres deux runs payes, trois decisions de la recette n'avaient
JAMAIS ete executees une seule fois :

    hub_strategy="checkpoint"   -- pousser le dossier COMPLET, pas les seuls
                                   fichiers de modelisation
    hub_always_push=True        -- attendre la poussee precedente plutot que
                                   de sauter la suivante en silence
    _push_from_checkpoint       -- la poussee elle-meme

La fumee ne pousse rien (`push_to_hub=not SMOKE`, pas de jeton d'ecriture) et
fait cinq pas ; le run reel est mort a 7 h 18, avant le pas 250. Les trois
etaient lues dans la source de `transformers`, jamais vues a l'oeuvre. C'est
pourtant d'elles que depend la survie d'un run de 35 h.

LA FORME DE LA REPETITION.
Une repetition n'atteint pas les regimes periodiques en DURANT PLUS
LONGTEMPS : elle les atteint en RACCOURCISSANT LES PERIODES. Ce mode publie
donc pour de vrai, dans la vraie quarantaine, avec les memes droits et les
memes `hub_*` que le run reel. Seules les periodes changent : deux pas, une
sauvegarde a chaque pas. Un mode qui pousserait ailleurs, ou autrement, ne
prouverait rien de ce qu'on cherche a prouver.

CE QU'IL REND MESURABLE, ET QUE RIEN NE MESURAIT.
1. La poussee ABOUTIT-elle -- droits, jeton, limites du depot.
2. COMBIEN DE TEMPS elle prend, et COMBIEN PESE un checkpoint LoRA. C'est le
   point le plus silencieux : `hub_always_push=True` fait ATTENDRE la poussee
   precedente. Si une poussee dure plus longtemps que la periode de
   sauvegarde, le run se serialise -- et le seul symptome serait un debit qui
   derive, sans un mot dans le log.
3. Que `last-checkpoint` est REECRIT et non accumule. Accumule, le depot de
   quarantaine grossirait 25 fois par epoque a `save_steps=50`.

CE MODULE LAISSE DES ARTEFACTS DANS LA QUARANTAINE, ET C'EST ASSUME : c'est un
depot explicitement non valide, et un run reel reecrira par-dessus. Le rapport
final le DIT, pour que personne ne prenne ces checkpoints pour ceux d'un
entrainement.
"""

import os
import pathlib
import time

REHEARSAL_ENV = "REHEARSE_CHECKPOINT"

# Deux pas, pas un. Une seule sauvegarde ne dirait ni si `last-checkpoint` est
# reecrit ou accumule, ni si la poussee precedente bloque la suivante -- or
# c'est justement l'attente bloquante de `hub_always_push=True` qu'on vient
# mesurer, et elle n'existe qu'a partir de la deuxieme.
REHEARSAL_MAX_STEPS = 2
REHEARSAL_SAVE_STEPS = 1

# COPIE du debit mesure sur le run reel du 2026-09-03 (l40sx1, 7 h 18 de
# parcours). Recopie ici parce que ce module tourne DANS le job, qui ne recoit
# que `scripts/training/` : il ne peut pas lire
# scripts/deploy/huggingface/job_stack.json. Le seul endroit ou la copie et la
# mesure se croisent est tests/deploy/test_hf_job_stack_pinning.py.
MEASURED_SECONDS_PER_STEP = 102

_MIB = 1024 * 1024


def rehearsing(environ=None) -> bool:
    """Le mode est-il demande ? Il PUBLIE : il ne s'allume jamais tout seul."""
    source = os.environ if environ is None else environ
    return source.get(REHEARSAL_ENV, "").strip().lower() in ("1", "true", "yes")


def directory_size_bytes(path) -> int:
    """La taille RECURSIVE d'un dossier de checkpoint, en octets.

    Recursive parce qu'un checkpoint est un dossier -- adaptateur,
    `optimizer.pt`, `scheduler.pt`, etat des RNG -- et que c'est tout cela qui
    voyage vers le Hub, donc tout cela qui fait la duree de la poussee. Un
    dossier absent rend 0 : ce module RAPPORTE, il ne meurt pas en mesurant.
    """
    root = pathlib.Path(path)
    if not root.is_dir():
        return 0
    return sum(item.stat().st_size for item in root.rglob("*") if item.is_file())


def classify_repo_files(files) -> dict:
    """Ce que les fichiers du depot disent de la strategie de poussee.

    `hub_strategy="checkpoint"` doit ecrire sous `last-checkpoint` et le
    REECRIRE a chaque fois. Tout dossier `checkpoint-<n>` a la racine est une
    accumulation : on les NOMME, parce qu'un booleen ne se diagnostique pas.
    """
    accumulated = set()
    has_last = False
    for name in files:
        head = name.split("/")[0]
        if head == "last-checkpoint":
            has_last = True
        elif head.startswith("checkpoint-"):
            accumulated.add(head)
    return {"has_last_checkpoint": has_last, "accumulated": sorted(accumulated)}


def build_probe(output_dir, records, clock=time.monotonic):
    """Un `TrainerCallback` qui chronometre chaque sauvegarde.

    Il mesure l'ecart entre la FIN DU PAS et la FIN DE LA SAUVEGARDE. C'est
    exactement l'intervalle ou `transformers` ecrit le checkpoint, appelle
    `_push_from_checkpoint`, et -- a partir de la deuxieme sauvegarde --
    ATTEND que la poussee precedente se termine. C'est donc la seule fenetre
    qui contienne le cout reel de la publication.

    L'import de `transformers` est differe dans la fonction : le module doit
    rester importable par la suite de tests sans tirer la pile ML.
    """
    from transformers import TrainerCallback

    class _CheckpointRehearsalProbe(TrainerCallback):
        def __init__(self):
            self._step_ended_at = None

        def on_step_end(self, args, state, control, **kwargs):
            self._step_ended_at = clock()

        def on_save(self, args, state, control, **kwargs):
            if self._step_ended_at is None:
                return
            step = state.global_step
            records.append(
                {
                    "step": step,
                    "seconds": round(clock() - self._step_ended_at, 3),
                    "bytes": directory_size_bytes(
                        pathlib.Path(output_dir) / f"checkpoint-{step}"
                    ),
                }
            )
            self._step_ended_at = None

    return _CheckpointRehearsalProbe()


def format_rehearsal_report(
    *, records, repo_files, quarantine_repo, real_save_steps
) -> str:
    """Le rapport, et il doit DISCRIMINER.

    Un instrument dont le rapport dit toujours « ok » est un instrument qu'on
    a paye pour rien. Les trois etats qu'un garde naif rendrait verts sont
    nommes explicitement : aucune sauvegarde observee, aucun checkpoint arrive
    dans le depot, et poussee plus longue que la periode.
    """
    period = real_save_steps * MEASURED_SECONDS_PER_STEP
    verdict = classify_repo_files(repo_files)
    lines = [
        "=" * 72,
        "REPETITION DE CHECKPOINT -- ce n'est PAS un entrainement",
        "=" * 72,
        f"  periode du run reel : save_steps={real_save_steps} a "
        f"{MEASURED_SECONDS_PER_STEP} s le pas, soit {period / 60:.0f} min "
        "entre deux sauvegardes",
        "",
        "Sauvegardes observees",
    ]

    problems = []
    if not records:
        lines.append("  AUCUNE sauvegarde n'a ete observee.")
        problems.append(
            "AUCUNE sauvegarde observee : la sonde n'a jamais ete appelee, ou "
            "aucun checkpoint n'a ete declenche. La repetition n'a rien "
            "mesure -- ne pas la lire comme un succes."
        )
    for record in records:
        lines.append(
            f"  pas {record['step']:<4} {record['seconds']:>9.1f} s   "
            f"{record['bytes'] / _MIB:.1f} Mio"
        )

    slowest = max((r["seconds"] for r in records), default=0.0)
    if records:
        lines += [
            "",
            f"  poussee la plus longue : {slowest:.1f} s "
            f"({slowest / period * 100:.1f} % de la periode)",
        ]
        if slowest > period:
            problems.append(
                f"VERDICT : la poussee NE TIENT PAS dans la periode "
                f"({slowest:.0f} s > {period:.0f} s). Avec "
                "hub_always_push=True, le trainer ATTEND la poussee "
                "precedente : le run se serialise et le debit derive, sans "
                "un mot dans le log. Remonter save_steps, ou alleger ce qui "
                "part."
            )

    lines += ["", f"Depot de quarantaine : {quarantine_repo}"]
    if not verdict["has_last_checkpoint"]:
        problems.append(
            "AUCUN checkpoint n'est arrive dans le depot : `last-checkpoint` "
            "est absent. C'est l'etat exact du run du 2026-09-03 -- trois "
            "fichiers, 0,6 Mo, sept heures perdues."
        )
    else:
        lines.append("  last-checkpoint : present")
    if verdict["accumulated"]:
        problems.append(
            "checkpoints ACCUMULES au lieu d'etre reecrits : "
            f"{verdict['accumulated']}. A save_steps={real_save_steps}, le "
            "depot gagnerait un dossier complet 25 fois par epoque."
        )

    lines.append("")
    if problems:
        lines.append(f"ECART -- {len(problems)} probleme(s) :")
        lines += [f"  - {problem}" for problem in problems]
    else:
        lines.append(
            f"VERDICT : la poussee tient dans la periode "
            f"({slowest:.0f} s sur {period:.0f} s), `last-checkpoint` est "
            "reecrit et non accumule."
        )

    lines += [
        "",
        f"CE QUI RESTE DANS {quarantine_repo} VIENT D'UNE REPETITION, PAS",
        "d'un entrainement : deux pas, aucune convergence, aucune valeur. Le",
        "depot est de toute facon non valide par construction, et le prochain",
        "run reel reecrira par-dessus.",
        "=" * 72,
    ]
    return "\n".join(lines)
