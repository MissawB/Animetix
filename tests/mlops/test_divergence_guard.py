"""Le garde de divergence : ce qu'il arrete, et ce qu'il laisse passer.

POURQUOI CE FICHIER EXISTE.
Le run reel du 2026-09-04 (36 h 50 de L40S) a diverge au pas 230 et a
continue jusqu'au pas 1207. Environ 25 heures et ~45 $ ont tourne sur des
poids NaN sans que rien ne s'en apercoive.

CE QUE CE FICHIER GARDE, ET DANS LES DEUX SENS.
Un garde qui leve trop tot tue un run de 35 h sur un lot malchanceux ; un
garde qui ne leve pas est ce qu'on avait deja. Les deux erreurs coutent le
meme prix, donc chaque regle est testee dans les deux sens : sur la trace
REELLE du run rate (il doit lever, et a un pas precis) et sur une trace saine
(il doit se taire).

LA TRACE DE REFERENCE est celle qui a ete lue dans
`last-checkpoint/trainer_state.json` du depot de quarantaine. Ce n'est pas un
scenario invente : c'est ce que le GPU a reellement produit.
"""

import math
import pathlib
import sys

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts" / "training"))

import divergence_guard as dg  # noqa: E402

# La trace du run 6a9a6a3be686246ca69a079c, telle que journalisee tous les 10
# pas. Les pas 10 a 190 sont resumes par leur forme (descente reguliere de
# 4.2264 a 0.6578, grad_norm entre 0.29 et 6.19) ; les pas qui comptent sont
# recopies a l'identique.
REAL_RUN = [
    (10, 4.2264, 6.1875),
    (20, 2.7275, 1.671875),
    (30, 1.5166, 1.1328125),
    (40, 1.0280, 0.61328125),
    (50, 0.8923, 0.640625),
    (60, 0.8436, 0.5390625),
    (70, 0.8452, 0.455078125),
    (80, 0.7941, 0.361328125),
    (90, 0.7546, 0.296875),
    (100, 0.7723, 0.396484375),
    (110, 0.7189, 0.34765625),
    (120, 0.7188, 0.3515625),
    (130, 0.7079, 0.322265625),
    (140, 0.6934, 0.34375),
    (150, 0.6679, 0.283203125),
    (160, 0.6851, 0.32421875),
    (170, 0.6450, 0.31640625),
    (180, 0.6558, 0.330078125),
    (190, 0.6578, 0.322265625),
    (200, 0.6347, 0.322265625),
    (210, 0.6865, 0.3203125),
    (220, 0.6729, 0.4140625),
    (230, 0.6874, 0.74609375),
    (240, 0.7717, 2.125),
    (250, 0.9789, 8.0625),
    (260, 1.7929, 76.0),
    (270, 4.6117, 95.0),
    (280, 6.4063, 32.5),
    (290, 6.2903, 23.5),
    (300, 6.4886, 11.875),
    (310, 6.2551, 15.5),
    (320, 0.0000, float("nan")),
    (330, 0.0000, float("nan")),
]


def replay(watcher, trace):
    """Rejoue une trace ; rend (pas d'arret, motif) ou (None, None)."""
    for step, loss, grad_norm in trace:
        reason = watcher.observe(step, {"loss": loss, "grad_norm": grad_norm})
        if reason is not None:
            return step, reason
    return None, None


# --- La trace reelle ------------------------------------------------------


def test_it_stops_the_run_that_actually_happened():
    """La seule mesure qui compte : ce garde aurait-il coupe CE run-la ?"""
    step, reason = replay(dg.DivergenceWatcher(), REAL_RUN)
    assert step is not None, (
        "Le garde a laisse passer la trace complete du run du 2026-09-04, "
        "NaN compris. C'est exactement la panne qu'il existe pour attraper."
    )
    assert step == 280, (
        f"Attendu un arret au pas 280 (deuxieme journal au-dessus du seuil), "
        f"obtenu {step}. Ce chiffre n'est pas cosmetique : c'est la difference "
        f"entre ~8 h payees et 37 h."
    )
    assert "minimum atteint" in reason


def test_the_healthy_prefix_alone_never_trips_it():
    """Les 230 premiers pas etaient sains -- le garde doit s'y taire.

    Sans ce test, un garde qui leve au premier journal passerait le test
    precedent haut la main et tuerait chaque run au pas 10.
    """
    healthy = [row for row in REAL_RUN if row[0] <= 230]
    step, reason = replay(dg.DivergenceWatcher(), healthy)
    assert step is None, f"Faux positif au pas {step} : {reason}"


def test_it_would_still_catch_the_run_without_the_spike_rule():
    """Filet de securite : meme desarmee, la regle du non-fini attrape le NaN.

    On desarme la regle de pic en repoussant son armement au-dela de la trace.
    Le garde doit alors lever au pas 320 -- plus tard, mais lever. Une
    dependance a une seule regle serait un point unique de defaillance sur un
    chemin qui coute 66 $ par erreur.
    """
    watcher = dg.DivergenceWatcher(arm_after_logs=10**6)
    step, reason = replay(watcher, REAL_RUN)
    assert step == 320, f"attendu 320, obtenu {step}"
    assert "grad_norm" in reason and "fini" in reason


# --- Regle 1 : le non-fini ------------------------------------------------


@pytest.mark.parametrize("key", ["loss", "grad_norm", "eval_loss"])
@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_any_non_finite_number_stops_immediately(key, value):
    """Aucune patience sur le non-fini : un NaN a deja contamine l'aval."""
    watcher = dg.DivergenceWatcher()
    assert watcher.observe(7, {key: value}) is not None


def test_the_non_finite_rule_is_armed_from_the_very_first_log():
    """Elle ne partage PAS le delai d'armement de la regle de pic.

    Un NaN au pas 3 doit tuer le run au pas 3 : attendre 100 pas pour le
    signaler n'aurait aucun sens, et c'est le genre de couplage qu'une seule
    variable partagee introduit sans bruit.
    """
    watcher = dg.DivergenceWatcher(arm_after_logs=10**6)
    assert watcher.observe(1, {"loss": float("nan")}) is not None


def test_an_eval_only_log_can_stop_the_run():
    """`eval_loss` etait nan aux pas 500, 750, 1000 et 1207 du run reel.

    Ces journaux ne portent PAS de `loss` d'entrainement : un garde qui ne
    lirait que `loss` les traverserait en silence.
    """
    watcher = dg.DivergenceWatcher()
    assert watcher.observe(500, {"eval_loss": float("nan")}) is not None


# --- Regle 2 : la loss exactement nulle -----------------------------------


def test_a_single_zero_loss_is_tolerated_but_two_are_not():
    """Un lot entierement masque rend 0.0 ; un modele mort le rend toujours."""
    watcher = dg.DivergenceWatcher()
    assert watcher.observe(10, {"loss": 0.0}) is None
    assert watcher.observe(20, {"loss": 0.0}) is not None


def test_the_zero_streak_resets_on_a_normal_log():
    """Deux zeros SEPARES ne sont pas une divergence."""
    watcher = dg.DivergenceWatcher()
    assert watcher.observe(10, {"loss": 0.0}) is None
    assert watcher.observe(20, {"loss": 0.7}) is None
    assert watcher.observe(30, {"loss": 0.0}) is None


def test_a_zero_loss_never_becomes_the_reference_minimum():
    """Sinon le seuil de pic tombe a 0 et TOUT devient un pic.

    C'est le mode de defaillance le plus vicieux du garde : apres un seul
    zero, un `best_loss` a 0.0 rendrait `0.0 * 3.0 = 0.0` et le journal sain
    suivant declencherait un faux arret.
    """
    watcher = dg.DivergenceWatcher(arm_after_logs=0)
    watcher.observe(10, {"loss": 0.5})
    watcher.observe(20, {"loss": 0.0})
    assert watcher.best_loss == 0.5
    assert watcher.observe(30, {"loss": 0.6}) is None
    assert watcher.observe(40, {"loss": 0.6}) is None


# --- Regle 3 : le pic -----------------------------------------------------


def test_the_spike_is_measured_against_the_minimum_not_the_previous_log():
    """Une montee LENTE et continue doit etre attrapee.

    Chaque pas ci-dessous est a moins de 3x du precedent : un garde qui
    comparerait au journal d'avant ne leverait jamais. C'est pourtant
    exactement la forme prise par le run du 2026-09-04 (0.63 -> 0.98 -> 1.79
    -> 4.61 -> 6.41).
    """
    watcher = dg.DivergenceWatcher(arm_after_logs=0)
    trace = [
        (10, 0.5, 0.3),
        (20, 0.9, 0.3),
        (30, 1.6, 0.3),
        (40, 2.9, 0.3),
        (50, 5.0, 0.3),
    ]
    step, _ = replay(watcher, trace)
    assert step is not None, "une montee lente a traverse le garde"


def test_the_spike_rule_stays_asleep_during_the_opening_descent():
    """Au depart la loss vaut 4.2 puis chute : rien la-dedans n'est un pic.

    Arme des le premier journal, la regle mordrait sur du bruit de demarrage.
    """
    opening = [row for row in REAL_RUN if row[0] <= 100]
    step, reason = replay(dg.DivergenceWatcher(), opening)
    assert step is None, f"faux positif au pas {step} : {reason}"


def test_a_lucky_first_batch_does_not_become_the_reference_minimum():
    """LE test qui justifie `arm_after_logs`, et il fallait le chercher.

    La descente du run reel (4.23 -> 0.65) ne prouve RIEN sur ce delai :
    une loss qui baisse ne franchit jamais un seuil qui vaut 3x son minimum.
    Le danger est l'inverse -- un premier lot anormalement facile fixe un
    minimum bas, et le retour a la normale devient un "pic".

    Ici : 0.30 au premier journal, puis des valeurs de debut d'entrainement
    parfaitement ordinaires. Sans delai d'armement, le seuil vaut 0.90 des le
    deuxieme journal et le run meurt au pas 30 -- 35 h de GPU tuees par un
    lot chanceux.
    """
    unlucky = [(10, 0.30, 0.3), (20, 2.10, 0.3), (30, 1.80, 0.3), (40, 1.60, 0.3)]
    step, reason = replay(dg.DivergenceWatcher(), unlucky)
    assert step is None, (
        f"faux positif au pas {step} sur un demarrage ordinaire : {reason}. "
        "C'est exactement ce que le delai d'armement existe pour empecher."
    )
    # Et la preuve que le delai est bien ce qui protege : desarme, ca tombe.
    step, _ = replay(dg.DivergenceWatcher(arm_after_logs=0), unlucky)
    assert step == 30, (
        "le meme demarrage sans delai d'armement devrait declencher un faux "
        f"arret au pas 30 ; obtenu {step}. Si ce n'est plus le cas, "
        "`arm_after_logs` ne protege plus rien et ce test ne mesure rien."
    )


def test_one_spike_alone_is_not_enough():
    """La patience vaut 2 : un seul lot malchanceux ne tue pas un run de 35 h."""
    watcher = dg.DivergenceWatcher(arm_after_logs=0)
    watcher.observe(10, {"loss": 0.5})
    assert watcher.observe(20, {"loss": 99.0}) is None
    assert watcher.observe(30, {"loss": 0.55}) is None
    assert watcher.observe(40, {"loss": 99.0}) is None


def test_a_loss_exactly_at_the_threshold_does_not_trip_it():
    """La comparaison est STRICTE. Un seuil inclusif rognerait la marge
    deliberement laissee au bruit ordinaire."""
    watcher = dg.DivergenceWatcher(arm_after_logs=0, patience=1)
    watcher.observe(10, {"loss": 1.0})
    assert watcher.observe(20, {"loss": 3.0}) is None
    assert watcher.observe(30, {"loss": 3.0001}) is not None


# --- Ce que le garde ne doit PAS lire -------------------------------------


def test_non_numeric_values_are_ignored():
    """`logs` porte aussi des chaines (`run_name`). Une comparaison contre
    une chaine ferait exploser le garde au milieu d'un run de 35 h."""
    watcher = dg.DivergenceWatcher(arm_after_logs=0)
    assert watcher.observe(10, {"loss": "nan"}) is None
    assert watcher.observe(30, {"loss": None}) is None


def test_a_boolean_is_not_read_as_a_loss():
    """`False` vaut 0 pour Python : lu comme une loss, il declenche la regle
    du zero et TUE un run sain.

    C'est le seul degat reel qu'un booleen puisse faire ici, et c'est celui
    qu'il fallait epingler -- une premiere version de ce test se contentait
    d'affirmer qu'un `grad_norm: True` ne changeait rien, ce qui reste vrai
    meme sans l'exclusion (1.0 est fini) : elle ne mesurait rien.
    """
    watcher = dg.DivergenceWatcher()
    assert watcher.observe(10, {"loss": False}) is None
    assert watcher.observe(20, {"loss": False}) is None, (
        "deux `False` consecutifs ont ete lus comme deux loss nulles et ont "
        "declenche un arret : un booleen ne doit jamais entrer dans la regle."
    )
    assert watcher.train_logs_seen == 0


def test_an_empty_or_missing_log_is_harmless():
    watcher = dg.DivergenceWatcher()
    assert watcher.observe(10, None) is None
    assert watcher.observe(10, {}) is None
    assert watcher.observe(10, {"learning_rate": 1e-4}) is None


def test_logs_without_a_training_loss_do_not_arm_the_spike_rule():
    """Seuls les journaux d'ENTRAINEMENT comptent vers l'armement.

    Sinon un run riche en evaluations armerait la regle sans qu'aucun
    minimum credible n'ait ete etabli.
    """
    watcher = dg.DivergenceWatcher()
    for step in range(50):
        watcher.observe(step, {"eval_loss": 1.2})
    assert watcher.train_logs_seen == 0
    assert watcher.armed is False


# --- La configuration se refuse a etre absurde ----------------------------


@pytest.mark.parametrize(
    "kwargs",
    [{"patience": 0}, {"patience": -1}, {"spike_factor": 1.0}, {"spike_factor": 0.5}],
)
def test_a_meaningless_configuration_is_refused(kwargs):
    """`patience=0` leverait avant toute observation ; `spike_factor<=1`
    ferait de chaque remontee ordinaire une divergence."""
    with pytest.raises(ValueError):
        dg.DivergenceWatcher(**kwargs)


# --- Le rapport doit se diagnostiquer seul --------------------------------


def test_the_report_names_the_step_the_reason_and_the_best_loss():
    watcher = dg.DivergenceWatcher()
    step, reason = replay(watcher, REAL_RUN)
    report = dg.format_abort_report(reason, step, watcher)
    assert "280" in report
    assert reason in report
    assert (
        "0.6347" in report
    ), "le minimum atteint doit figurer : c'est lui qui dit ou reprendre"
    assert "RIEN NE SERA PUBLIE" in report


# --- Le callback et son auto-test -----------------------------------------


class _FakeState:
    def __init__(self, step):
        self.global_step = step


def test_the_callback_raises_and_carries_the_report():
    guard = dg.build_divergence_guard()
    guard.on_log(None, _FakeState(10), None, logs={"loss": 0.7, "grad_norm": 0.3})
    with pytest.raises(dg.DivergenceAbort) as caught:
        guard.on_log(None, _FakeState(20), None, logs={"loss": float("nan")})
    assert "DIVERGENCE" in str(caught.value)


def test_the_selftest_passes_against_the_real_callback():
    assert "arme" in dg.selftest()


def test_the_selftest_fails_when_the_guard_cannot_raise():
    """L'auto-test doit DISCRIMINER : un garde inerte doit le faire echouer.

    C'est la seule facon de savoir que l'auto-test mesure quelque chose. On
    lui passe un constructeur qui rend un callback muet.
    """

    class _Inert:
        def on_log(self, *args, **kwargs):
            return None

    with pytest.raises(AssertionError, match="INOPERANT"):
        dg.selftest(build=_Inert)


def test_the_selftest_fails_when_the_guard_raises_on_everything():
    """Un garde qui leve TOUJOURS passerait un auto-test naif, puis tuerait
    le run au pas 10. L'auto-test verifie donc aussi le journal sain."""

    class _Paranoid:
        def on_log(self, *args, **kwargs):
            raise dg.DivergenceAbort("tout est suspect")

    with pytest.raises(dg.DivergenceAbort):
        dg.selftest(build=_Paranoid)


# --- Le lien avec la recette ----------------------------------------------


def test_the_recipe_lowered_the_learning_rate_and_pinned_the_clipping():
    """Les deux autres correctifs du 2026-09-06, gardes ici parce qu'un
    `git revert` distrait les remettrait a 2e-4 sans qu'un test ne parle.

    `max_grad_norm` surtout : non pose, il ne vaut pas zero, il retombe au
    defaut 1.0 de `transformers`. Son absence est donc INVISIBLE -- c'est
    exactement l'etat du run qui a diverge.
    """
    source = (REPO_ROOT / "scripts" / "training" / "train_otaku_qwen38.py").read_text(
        encoding="utf-8"
    )
    assert "learning_rate=1e-4," in source
    assert "learning_rate=2e-4," not in source
    assert "max_grad_norm=0.3," in source
    assert "trainer.add_callback(build_divergence_guard())" in source
    assert "except DivergenceAbort" in source


def test_the_guard_is_wired_before_train_and_the_abort_skips_publication():
    """L'ORDRE est la garantie, pas la presence.

    Le garde ajoute APRES `trainer.train()` ne verrait rien ; le `except` qui
    ne sortirait pas laisserait le script continuer vers `save_model()`, qui
    PUBLIE. Au moment de l'arret les poids peuvent n'etre que degrades, donc
    check_adapter_sane les laisserait passer en vert.
    """
    source = (REPO_ROOT / "scripts" / "training" / "train_otaku_qwen38.py").read_text(
        encoding="utf-8"
    )
    wired = source.index("trainer.add_callback(build_divergence_guard())")
    trains = source.index("trainer.train()")
    saves = source.index("trainer.save_model()")
    handler = source.index("except DivergenceAbort")
    exits = source.index("raise SystemExit(1)")
    assert wired < trains, "le garde est ajoute apres l'entrainement : il ne verra rien"
    assert trains < handler < exits < saves, (
        "la sortie doit tomber ENTRE le rattrapage et save_model(), sinon un "
        "adaptateur divergent est publie"
    )


def test_the_numbers_in_the_docstring_match_the_defaults():
    """Le module JUSTIFIE 3.0 et 2 par la trace reelle. Si les defauts
    bougent sans que la justification suive, le commentaire ment."""
    assert dg.DEFAULT_SPIKE_FACTOR == 3.0
    assert dg.DEFAULT_PATIENCE == 2
    threshold = 0.6347 * dg.DEFAULT_SPIKE_FACTOR
    assert 1.7929 < threshold, "le pas 260 doit rester SOUS le seuil"
    assert 4.6117 > threshold, "le pas 270 doit passer AU-DESSUS"
    assert math.isclose(threshold, 1.9041, rel_tol=1e-3)
