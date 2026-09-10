"""Arreter un entrainement DES QU'IL DIVERGE, et non 25 h plus tard.

POURQUOI CE MODULE EXISTE.
Le run reel du 2026-09-04 (job 6a9a6a3be686246ca69a079c, l40sx1, 36 h 50) a
parcouru ses 1207 pas jusqu'au bout et n'a rien produit. Sa trace :

    pas 200   loss 0.635   grad_norm 0.32     <- sain, et stable depuis 200 pas
    pas 230   loss 0.687   grad_norm 0.75
    pas 240   loss 0.772   grad_norm 2.13
    pas 250   loss 0.979   grad_norm 8.06
    pas 260   loss 1.793   grad_norm 76.0
    pas 270   loss 4.612   grad_norm 95.0
    pas 320   loss 0.0000  grad_norm nan      <- les poids sont morts
    ...
    pas 1207  loss 0.0000  grad_norm nan

Entre le pas 320 et le pas 1207, 887 pas -- environ 25 heures et ~45 $ de L40S
-- ont tourne sur des poids deja NaN. RIEN NE L'A ARRETE. Le seul garde de
sante du depot (check_adapter_sane) s'execute APRES `trainer.train()` : il a
bien refuse de publier (512 tenseurs sur 512 etaient NaN), mais il ne pouvait
plus rendre les 25 heures.

CE QUE CE MODULE CHANGE.
Il regarde ce que `transformers` journalise DEJA -- rien de neuf a calculer,
aucun cout par pas -- et leve des que la trace cesse d'etre celle d'un
entrainement. Sur la trace ci-dessus il aurait leve au pas 280 : ~8 h payees
au lieu de 37 h.

POURQUOI LEVER PLUTOT QUE DEMANDER UN ARRET PROPRE.
`control.should_training_stop = True` termine la boucle NORMALEMENT : le
script continue ensuite vers `trainer.save_model()`, qui PUBLIE dans la
quarantaine. Au pas 280 les poids ne sont pas encore NaN -- juste en train
d'exploser -- donc check_adapter_sane les laisserait passer, et un adaptateur
degrade serait publie avec un garde vert. Une exception coupe le chemin de
publication en meme temps que l'entrainement, ce qui est exactement
l'intention.

LES TROIS REGLES, ET POURQUOI TROIS.
Une seule regle sur le non-fini aurait attrape ce run-la (au pas 320), mais
seulement une fois les poids DEJA detruits. La regle de pic attrape la MONTEE,
40 pas plus tot, quand le dernier checkpoint est encore utilisable. Et la
regle du zero existe parce qu'une loss exactement nulle est le symptome
silencieux d'une passe avant deja empoisonnee : elle ne depend pas de la
presence de `grad_norm` dans le log, qui n'est pas garantie a tous les pas.
"""

import math

# 3.0, et le chiffre se lit sur la trace du 2026-09-04. Le minimum atteint y
# etait 0.635 ; le seuil vaut donc 1.90. Le pas 260 (1.793) reste EN DESSOUS,
# le pas 270 (4.612) passe au-dessus. Un facteur plus serre -- 2.0, seuil 1.27
# -- ferait lever des le pas 260, mais confondrait aussi une remontee
# ordinaire de fin d'epoque avec une divergence. 3.0 laisse passer tout ce
# qu'un entrainement sain fait et n'a rien laisse passer de ce run-la.
DEFAULT_SPIKE_FACTOR = 3.0

# DEUX journaux consecutifs, pas un. A logging_steps=10 c'est 20 pas de
# confirmation, soit ~34 min sur l40sx1 : le prix de ne pas tuer un run de 35 h
# sur un seul lot malchanceux. Sur la trace du 2026-09-04 la condition tient
# aux pas 270 ET 280 : l'arret tombe au pas 280.
DEFAULT_PATIENCE = 2

# La regle de pic ne s'arme qu'apres 10 journaux (= 100 pas a
# logging_steps=10). Avant, la loss DESCEND de 4.23 a 0.9 : le minimum courant
# n'a pas encore de sens, et tout ecart contre lui serait du bruit de depart.
# Ce delai ne desarme pas les deux autres regles -- un NaN au pas 3 doit tuer
# le run au pas 3.
DEFAULT_ARM_AFTER_LOGS = 10

# Les cles que `transformers` met dans `logs`. `grad_norm` n'est pas garanti a
# tous les pas (il manque, par exemple, sur les journaux d'evaluation) ;
# `eval_loss` n'apparait qu'aux pas d'evaluation. On lit ce qui est la.
_FINITE_KEYS = ("loss", "grad_norm", "eval_loss")


class DivergenceAbort(RuntimeError):
    """L'entrainement a diverge ; poursuivre ne fait que payer du GPU."""


def _numeric(value):
    """La valeur si elle est un nombre reel, sinon None.

    `bool` est exclu explicitement : c'est un `int` pour Python, et un
    `True` glisse dans un log ferait comparer un booleen a une loss.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


class DivergenceWatcher:
    """L'etat des trois regles, sans aucune dependance a `transformers`.

    Separe du callback EXPRES : c'est ici qu'est toute la decision, donc c'est
    ici que les tests mordent. Un callback qui melangerait la decision et le
    protocole de `transformers` ne serait testable qu'en montant la pile ML.
    """

    def __init__(
        self,
        spike_factor=DEFAULT_SPIKE_FACTOR,
        patience=DEFAULT_PATIENCE,
        arm_after_logs=DEFAULT_ARM_AFTER_LOGS,
    ):
        if patience < 1:
            raise ValueError("patience doit valoir au moins 1")
        if spike_factor <= 1.0:
            raise ValueError("spike_factor doit etre strictement superieur a 1")
        self.spike_factor = float(spike_factor)
        self.patience = int(patience)
        self.arm_after_logs = int(arm_after_logs)
        self.best_loss = None
        self.train_logs_seen = 0
        self._spike_streak = 0
        self._zero_streak = 0

    @property
    def armed(self) -> bool:
        """La regle de PIC est-elle en service ? Les deux autres le sont toujours."""
        return self.train_logs_seen > self.arm_after_logs and self.best_loss is not None

    def observe(self, step, logs):
        """Rend la raison de l'arret, ou None pour continuer.

        Ne leve pas : c'est une fonction de decision. Le callback leve.
        """
        if not logs:
            return None

        # REGLE 1 -- le non-fini. Toujours armee, aucune patience : un NaN ne
        # se confirme pas, il a deja contamine tous les poids en aval.
        for key in _FINITE_KEYS:
            value = _numeric(logs.get(key))
            if value is not None and not math.isfinite(value):
                return (
                    f"`{key}` n'est plus un nombre fini au pas {step} "
                    f"(valeur : {logs.get(key)}). Les poids sont detruits : "
                    "tout pas supplementaire est du GPU paye pour rien."
                )

        loss = _numeric(logs.get("loss"))
        if loss is None:
            # Journal sans loss d'entrainement (evaluation seule, ou resume de
            # fin de run). Il ne compte pas dans `train_logs_seen`, sinon la
            # regle de pic s'armerait sur des journaux qui ne la nourrissent
            # pas.
            return None
        self.train_logs_seen += 1

        # REGLE 2 -- la loss exactement nulle. Une passe avant empoisonnee
        # rend 0.0 tout rond ; un entrainement de langue, jamais. Deux
        # journaux, pour ne pas mourir sur un lot entierement masque.
        if loss == 0.0:
            self._zero_streak += 1
            if self._zero_streak >= self.patience:
                return (
                    f"loss exactement 0.0 sur {self._zero_streak} journaux "
                    f"consecutifs (jusqu'au pas {step}). Un modele de langue "
                    "n'atteint pas zero : la passe avant est empoisonnee."
                )
            return None
        self._zero_streak = 0

        # REGLE 3 -- le pic, mesure contre le MINIMUM ATTEINT et non contre le
        # journal precedent. Contre le precedent, une montee lente et continue
        # (0.6 -> 0.9 -> 1.3 -> 1.9 ...) ne declencherait jamais : chaque pas
        # est a moins de 3x du pas d'avant. C'est pourtant exactement la forme
        # qu'a prise ce run-la.
        threshold = None
        if self.armed:
            threshold = self.best_loss * self.spike_factor
            if loss > threshold:
                self._spike_streak += 1
                if self._spike_streak >= self.patience:
                    return (
                        f"loss {loss:.4f} au-dessus de {threshold:.4f} "
                        f"({self.spike_factor:g} x le minimum atteint "
                        f"{self.best_loss:.4f}) sur {self._spike_streak} "
                        f"journaux consecutifs, jusqu'au pas {step}. "
                        "L'entrainement monte au lieu de descendre."
                    )
                return None
            self._spike_streak = 0

        if self.best_loss is None or loss < self.best_loss:
            self.best_loss = loss
        return None


def format_abort_report(reason, step, watcher) -> str:
    """Le message que le job laisse derriere lui. Il doit se diagnostiquer seul."""
    best = "aucun" if watcher.best_loss is None else f"{watcher.best_loss:.4f}"
    return "\n".join(
        [
            "=" * 72,
            "DIVERGENCE -- l'entrainement est arrete, RIEN NE SERA PUBLIE",
            "=" * 72,
            f"  pas atteint          : {step}",
            f"  minimum de loss vu   : {best}",
            f"  journaux d'entrainement observes : {watcher.train_logs_seen}",
            "",
            f"  MOTIF : {reason}",
            "",
            "  Le dernier checkpoint pousse dans la quarantaine est ANTERIEUR",
            "  a ce pas (save_steps). Il peut etre sain -- le verifier avec",
            "  scripts/training/check_adapter_sane.py AVANT de s'en servir.",
            "",
            "  Ce garde existe parce que le run du 2026-09-04 a paye 25 h de",
            "  L40S sur des poids deja NaN. Le desarmer, c'est racheter ces",
            "  25 heures.",
            "=" * 72,
        ]
    )


def build_divergence_guard(watcher=None):
    """Un `TrainerCallback` qui LEVE `DivergenceAbort` des que la trace derape.

    L'import de `transformers` est differe dans la fonction pour que ce module
    reste importable par la suite de tests sans tirer la pile ML -- meme
    raison que dans checkpoint_rehearsal.build_probe.
    """
    from transformers import TrainerCallback

    guard_watcher = DivergenceWatcher() if watcher is None else watcher

    class _DivergenceGuard(TrainerCallback):
        watcher = guard_watcher

        def on_log(self, args, state, control, logs=None, **kwargs):
            step = getattr(state, "global_step", None)
            reason = guard_watcher.observe(step, logs)
            if reason is not None:
                raise DivergenceAbort(format_abort_report(reason, step, guard_watcher))

    return _DivergenceGuard()


def selftest(build=build_divergence_guard) -> str:
    """Prouver DANS LE JOB que le garde leve vraiment, avant de lancer 35 h.

    Un garde n'est utile que si sa branche d'arret s'execute. Celle-ci ne
    s'execute jamais sur un run sain : elle ne serait exercee que le jour ou
    tout va mal, c'est-a-dire jamais avant de dependre d'elle. Ce test coute
    quelques microsecondes, tourne dans l'image du job avec le vrai
    `transformers`, et echoue bruyamment si le protocole du callback a change
    entre deux majeures.

    Il verifie les deux sens : le garde LAISSE PASSER un journal sain, et il
    LEVE sur un journal non fini. Sans le premier, un garde qui leve toujours
    passerait le test et tuerait le run au pas 10.
    """

    class _State:
        global_step = 42

    guard = build()
    guard.on_log(None, _State(), None, logs={"loss": 0.7, "grad_norm": 0.3})

    try:
        guard.on_log(
            None, _State(), None, logs={"loss": 0.7, "grad_norm": float("nan")}
        )
    except DivergenceAbort:
        return "Garde de divergence : arme et verifie (laisse passer le sain, leve sur NaN)."
    raise AssertionError(
        "GARDE DE DIVERGENCE INOPERANT : un `grad_norm` NaN ne l'a pas fait "
        "lever. Ne pas lancer l'entrainement -- c'est precisement la panne "
        "qui a coute 25 h de L40S le 2026-09-04."
    )
