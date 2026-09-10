"""Le dépôt canonique ne doit pas pouvoir être atteint sans GO.

La plateforme retenue pour l'entraînement est **Hugging Face Jobs**, dont
l'environnement est éphémère : tout ce qui n'est pas poussé sur le Hub
disparaît avec le job. Un crash ou un dépassement de `--timeout` à l'heure 20
perdrait donc les 20 heures — c'est précisément pour ça que la recette
d'origine (`scripts/deploy/huggingface/hf_train_qwen35.py`) publiait à chaque
sauvegarde.

La sortie est un **dépôt de quarantaine** : les checkpoints y vont pendant
l'entraînement, et le dépôt canonique n'est atteint qu'**après le GO de la
barrière d'évaluation**.

Ce fichier ne cherche pas la chaîne « quarantine » quelque part. Il EXÉCUTE :

- la résolution du nom (une seule source, jamais recopiée) ;
- le bloc `SFTConfig(...)` avec une doublure qui enregistre les kwargs réels ;
- la queue du script d'entraînement, pour constater quels dépôts sont
  réellement nommés ;
- `export_otaku_adapter.sh` en entier, avec un PATH truqué, pour constater
  qu'aucun `hf upload` ne vise le dépôt canonique sur un NO-GO.
"""

import ast
import os
import pathlib
import re
import shutil
import subprocess
import sys
import types

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
TRAINING_DIR = REPO_ROOT / "scripts" / "training"
SCRIPT_PATH = TRAINING_DIR / "train_otaku_qwen38.py"
EXPORT_PATH = TRAINING_DIR / "export_otaku_adapter.sh"
HUB_REPOS_PATH = TRAINING_DIR / "hub_repos.py"
SPEC_PATH = REPO_ROOT / "docs" / "specs" / "2026-08-26-otaku-finetune-qwen38-design.md"

SCRIPT = SCRIPT_PATH.read_text(encoding="utf-8")
EXPORT = EXPORT_PATH.read_text(encoding="utf-8")

CANONICAL = "MissawB/otaku-qwen38-27b-adapter"


if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.training.hub_repos import (  # noqa: E402
    QUARANTINE_SUFFIX,
    is_quarantine,
    publish_quarantine_readme,
    quarantine_readme,
    quarantine_repo,
)

QUARANTINE = quarantine_repo(CANONICAL)


# ===========================================================================
# 1. Le nom de la quarantaine DÉRIVE du canonique — une seule source
# ===========================================================================


def test_the_quarantine_name_is_derived_not_copied():
    assert quarantine_repo(CANONICAL) == CANONICAL + QUARANTINE_SUFFIX
    # La dérivation suit le canonique : renommer l'un renomme l'autre.
    assert quarantine_repo("acme/autre-adaptateur").startswith("acme/autre-adaptateur")
    assert quarantine_repo("acme/autre-adaptateur") != quarantine_repo(CANONICAL)


def test_the_quarantine_is_never_the_canonical():
    """Anti-vacuité : une dérivation identité rendrait tout ce fichier muet."""
    assert quarantine_repo(CANONICAL) != CANONICAL
    assert is_quarantine(quarantine_repo(CANONICAL))
    assert not is_quarantine(CANONICAL)


def test_quarantining_a_quarantine_is_refused():
    """`quarantine_repo(quarantine_repo(x))` produirait un troisième dépôt,
    et un script qui promeut « depuis la quarantaine » viserait le mauvais."""
    with pytest.raises(ValueError):
        quarantine_repo(quarantine_repo(CANONICAL))
    with pytest.raises(ValueError):
        quarantine_repo("")


def _literal_strings(source: str) -> list:
    return [
        node.value
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    ]


def test_no_script_hardcodes_the_quarantine_repo_name():
    """Le nom dérivé ne doit exister QU'À UN ENDROIT : la fonction qui le
    calcule. Recopié dans le script d'entraînement ou dans l'export, il
    divergerait au premier renommage du dépôt canonique — et l'export
    promouvrait depuis un dépôt que personne n'alimente."""
    derived_name = QUARANTINE.rsplit("/", 1)[-1]

    for path in (SCRIPT_PATH, EXPORT_PATH):
        text = path.read_text(encoding="utf-8")
        assert derived_name not in text, (
            f"{path.name} écrit le nom de la quarantaine en dur "
            f"({derived_name}) au lieu de le dériver du dépôt canonique."
        )

    # Dans hub_repos.py lui-même, le nom complet ne doit pas non plus être
    # écrit : seul le SUFFIXE est une constante.
    hub_repos_literals = _literal_strings(HUB_REPOS_PATH.read_text(encoding="utf-8"))
    assert derived_name not in hub_repos_literals


def test_the_export_asks_the_single_source_for_the_quarantine_name():
    """Mesuré en EXÉCUTANT la ligne de dérivation du script shell, pas en la
    relisant : la valeur obtenue doit être celle de `quarantine_repo()`."""
    bash = shutil.which("bash")
    if bash is None:
        pytest.skip("bash introuvable sur cette machine")
    match = re.search(
        r"^QUARANTINE_REPO=(?P<expr>.+)$",
        EXPORT,
        re.MULTILINE,
    )
    assert match, "export_otaku_adapter.sh ne résout plus de QUARANTINE_REPO"
    script = (
        f'REPO_ROOT="{REPO_ROOT.as_posix()}"\n'
        f'REPO="{CANONICAL}"\n'
        f"QUARANTINE_REPO={match.group('expr')}\n"
        'printf "%s" "$QUARANTINE_REPO"\n'
    )
    result = subprocess.run(
        [bash, "-c", script],
        capture_output=True,
        text=True,
        timeout=120,
        cwd=str(REPO_ROOT),
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == QUARANTINE, (
        "la dérivation du shell ne rend pas la même valeur que "
        f"quarantine_repo() : {result.stdout.strip()!r} != {QUARANTINE!r}"
    )


# ===========================================================================
# 2. L'entraînement ne nomme JAMAIS le dépôt canonique comme cible
# ===========================================================================


def _cr():
    """Le module frere `checkpoint_rehearsal`, importe comme le job l'importe."""
    import sys

    path = str(REPO_ROOT / "scripts" / "training")
    if path not in sys.path:
        sys.path.insert(0, path)
    import checkpoint_rehearsal

    return checkpoint_rehearsal


def _script_literal(name: str):
    """Une affectation litterale de premier niveau de la recette, lue dans
    son AST -- pas une copie ecrite dans ce fichier."""
    import ast

    for node in ast.parse(SCRIPT).body:
        if isinstance(node, ast.Assign) and any(
            getattr(target, "id", None) == name for target in node.targets
        ):
            return ast.literal_eval(node.value)
    raise AssertionError(name + " introuvable dans la recette")


def _execute_sft_config(smoke: bool, rehearsal: bool = False) -> dict:
    """Exécute la tranche `config = SFTConfig(...)` avec une doublure.

    Les kwargs enregistrés sont ceux réellement passés — un `push_to_hub=True`
    cité dans un commentaire, ou un `hub_strategy` posé dans une branche morte,
    ne peuvent pas tromper cette mesure."""
    block = SCRIPT[
        SCRIPT.index("config = SFTConfig(") : SCRIPT.index("peft_config = LoraConfig(")
    ]
    recorded: dict = {}

    def fake_sft_config(**kwargs):
        recorded.update(kwargs)
        return types.SimpleNamespace(**kwargs)

    namespace = {
        "SFTConfig": fake_sft_config,
        "SMOKE": smoke,
        # Les constantes de la repetition de checkpoint viennent du module
        # FRERE, pas d'une copie ecrite ici : le test doit mesurer ce que la
        # recette produit, pas ce qu'on lui souffle.
        "REHEARSAL": rehearsal,
        "REHEARSAL_MAX_STEPS": _cr().REHEARSAL_MAX_STEPS,
        "REHEARSAL_SAVE_STEPS": _cr().REHEARSAL_SAVE_STEPS,
        "REAL_SAVE_STEPS": _script_literal("REAL_SAVE_STEPS"),
        "HUB_MODEL_ID": CANONICAL,
        "QUARANTINE_REPO": QUARANTINE,
        "HF_TOKEN": "fake-token",
        "model_init_kwargs": {},
    }
    exec(compile(block, "<sft-config>", "exec"), namespace)  # noqa: S102
    return recorded


def test_the_harness_reads_the_real_sft_config_kwargs():
    """Anti-vacuité : sans ce contrôle, un bloc qui n'appellerait plus
    SFTConfig laisserait tous les tests suivants passer sur un dict vide."""
    recorded = _execute_sft_config(smoke=False)
    assert recorded, "la doublure n'a enregistré aucun kwarg"
    assert recorded["output_dir"]
    assert recorded["max_length"] == 4096


def test_the_training_publishes_to_the_quarantine_never_to_the_canonical():
    recorded = _execute_sft_config(smoke=False)

    assert recorded["hub_model_id"] == QUARANTINE, (
        "la publication automatique de transformers vise "
        f"{recorded['hub_model_id']!r}. Le dépôt canonique doit rester "
        "inaccessible à l'entraînement : il n'est atteint qu'après le GO."
    )
    assert recorded["hub_model_id"] != CANONICAL


def test_checkpoints_reach_the_hub_during_training():
    """HF Jobs est éphémère : sans publication intermédiaire, un crash à
    l'heure 20 perd les 20 heures."""
    recorded = _execute_sft_config(smoke=False)

    assert recorded["push_to_hub"] is True, (
        "push_to_hub est faux : rien n'atteint le Hub avant la toute fin, et "
        "un job éphémère qui meurt en route ne laisse RIEN."
    )
    assert recorded["save_strategy"] == "steps"
    assert recorded["save_steps"] > 0


def test_the_pushed_checkpoints_are_actually_resumable():
    """LE PIÈGE. `hub_strategy="every_save"` — la valeur que la recette HF
    Jobs d'origine utilisait — ne pousse QUE les fichiers de modélisation :
    `_push_from_checkpoint` appelle `upload_folder(..., ignore_patterns=["_*",
    "checkpoint-*"])`. Ni `optimizer.pt`, ni `scheduler.pt`, ni
    `trainer_state.json`, ni l'état des RNG.

    Reprendre depuis un tel « checkpoint », c'est repartir avec les poids de
    l'adaptateur mais un optimiseur Adam remis à zéro et un scheduler de LR
    relancé depuis le début — une reprise qui a l'air d'en être une. Seules
    `checkpoint` et `all_checkpoints` poussent le dossier complet."""
    recorded = _execute_sft_config(smoke=False)

    assert recorded["hub_strategy"] in ("checkpoint", "all_checkpoints"), (
        f"hub_strategy={recorded['hub_strategy']!r} ne pousse pas l'état de "
        "l'optimiseur : la reprise après crash serait illusoire."
    )


def test_that_fact_about_transformers_is_measured_not_assumed():
    """Le test ci-dessus repose sur un fait de `transformers`. On le lit dans
    la source installée : s'il cesse d'être vrai, c'est le raisonnement qu'il
    faut relire, pas le garde qu'il faut garder tel quel."""
    source = _transformers_trainer_source()
    if source is None:
        pytest.skip("transformers n'est pas installé dans cet environnement")

    body = source[source.index("def _push_from_checkpoint") :]
    body = body[: body.index("def _finish_current_push")]
    assert 'ignore_patterns=["_*", f"{PREFIX_CHECKPOINT_DIR}-*"]' in body, (
        "le push de checkpoint n'exclut plus le dossier checkpoint-* : "
        "l'argument de test_the_pushed_checkpoints_are_actually_resumable "
        "doit être relu."
    )
    assert (
        "if self.args.hub_strategy in [HubStrategy.CHECKPOINT, "
        "HubStrategy.ALL_CHECKPOINTS]:" in body
    ), "les stratégies qui poussent le dossier complet ont changé de nom."


def test_a_checkpoint_push_is_never_silently_skipped():
    """`_push_from_checkpoint` RENONCE au push quand le précédent n'est pas
    terminé et que `hub_always_push` est faux — le défaut. Sur un upload de
    plusieurs gigaoctets, la quarantaine se retrouverait avec un checkpoint
    plus vieux que ce que le log laisse croire, sans un mot."""
    recorded = _execute_sft_config(smoke=False)

    assert recorded.get("hub_always_push") is True, (
        "hub_always_push n'est pas posé : transformers saute un push de "
        "checkpoint quand le précédent est encore en vol, en silence."
    )

    source = _transformers_trainer_source()
    if source is None:
        pytest.skip("transformers n'est pas installé dans cet environnement")
    assert (
        "if not self.args.hub_always_push and self.push_in_progress is not None"
        in source
    ), "le mécanisme du saut silencieux a changé : relire le garde."


def test_a_smoke_run_pushes_nothing_at_all():
    """La fumée tourne sans jeton d'écriture (`probe_ollama_adapter.sh`) : un
    push la ferait échouer à la fin, et polluerait la quarantaine avec un
    adaptateur de cinq pas."""
    recorded = _execute_sft_config(smoke=True)
    assert recorded["push_to_hub"] is False


def _transformers_trainer_source():
    import sysconfig

    candidates = [
        pathlib.Path(sysconfig.get_paths()[key]) / "transformers" / "trainer.py"
        for key in ("purelib", "platlib")
    ]
    candidates += list(
        pathlib.Path(sys.prefix).glob("**/site-packages/transformers/trainer.py")
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate.read_text(encoding="utf-8", errors="replace")
    return None


# ===========================================================================
# 3. La carte de quarantaine se dénonce elle-même
# ===========================================================================


def test_the_quarantine_card_denounces_itself():
    """La carte est en ANGLAIS depuis le 2026-09-08 : elle s'adresse aux
    lecteurs du Hub. Les quatre propriétés gardées ici sont inchangées — seule
    la langue dans laquelle on les cherche a bougé. Traduire la carte sans
    traduire ces expressions aurait rendu le garde vacuant : il aurait cherché
    du français dans un texte anglais et n'aurait plus rien mesuré."""
    card = quarantine_readme(CANONICAL)
    head = card[:600]

    assert "quarantine" in head.lower()
    assert re.search(r"has NOT passed|has not passed", head), (
        "la carte ne dit pas que ce contenu n'a pas passé la barrière " "d'évaluation."
    )
    assert re.search(r"evaluation gate", head, re.IGNORECASE)
    assert re.search(r"must not be served", head, re.IGNORECASE), (
        "la carte ne dit pas quoi NE PAS faire. Ce projet a déjà laissé un "
        "adaptateur corrompu publié pendant des mois."
    )
    # Le dépôt canonique est nommé : le lecteur doit savoir où l'artefact
    # validé se trouvera, s'il finit par exister.
    assert CANONICAL in card


def test_the_quarantine_card_carries_no_french_leftovers():
    """Anti-traduction-partielle. Une carte à moitié traduite est pire qu'une
    carte française : le lecteur anglophone lit la moitié qu'il comprend et
    saute l'avertissement."""
    card = quarantine_readme(CANONICAL)
    for francais in ("barrière", "quarantaine", "dépôt", "entraînement", "servi"):
        assert (
            francais not in card.lower()
        ), f"la carte de quarantaine contient encore du français : {francais!r}"


def test_the_quarantine_card_names_the_gate_that_would_validate_it():
    card = quarantine_readme(CANONICAL)
    assert "evaluate_otaku_adapter.py" in card


def test_the_card_is_not_the_canonical_repos_card():
    """Anti-vacuité inversée : la carte de quarantaine promue telle quelle sur
    le dépôt canonique en ferait un dépôt qui se déclare invalide. L'export
    doit l'exclure — c'est vérifié plus bas ; ici on constate seulement que la
    carte est bien spécifique à la quarantaine."""
    assert QUARANTINE_SUFFIX.strip("-") in quarantine_readme(CANONICAL).lower()


class _FakeHfApi:
    def __init__(self):
        self.calls: list = []

    def create_repo(self, repo_id, **kwargs):
        self.calls.append(("create_repo", repo_id, kwargs))

    def upload_file(self, **kwargs):
        self.calls.append(("upload_file", kwargs.get("repo_id"), kwargs))


def test_publish_quarantine_readme_uploads_the_card_to_the_quarantine():
    api = _FakeHfApi()

    publish_quarantine_readme(api, CANONICAL, QUARANTINE)

    uploads = [call for call in api.calls if call[0] == "upload_file"]
    assert uploads, "aucune carte n'est envoyée"
    _kind, repo_id, kwargs = uploads[-1]
    assert repo_id == QUARANTINE
    assert kwargs["path_in_repo"] == "README.md"
    payload = kwargs["path_or_fileobj"]
    assert isinstance(payload, (bytes, bytearray))
    assert "quarantine" in payload.decode("utf-8").lower()
    assert CANONICAL not in [
        call[1] for call in api.calls
    ], "publish_quarantine_readme touche au dépôt canonique."


# ===========================================================================
# 4. La queue du script : quels dépôts sont réellement nommés
# ===========================================================================


def _trackio_finish_without_a_run():
    """`trackio.finish()` de trackio 0.37.0 quand aucun run n'est ouvert."""
    raise RuntimeError("Call trackio.init() before trackio.finish().")


def _sanity(sane: bool = True, all_lora_b_zero: bool = False) -> dict:
    return {
        "path": "fake-adapter-dir/adapter_model.safetensors",
        "tensor_count": 4,
        "nan_tensors": (
            [] if sane else [("layers.7.self_attn.q_proj.lora_A.weight", 8, 16)]
        ),
        "inf_tensors": [],
        "zero_tensors": [],
        "lora_b_count": 2,
        "lora_b_zero_count": 2 if all_lora_b_zero else 0,
        "all_lora_b_zero": all_lora_b_zero,
        "sane": sane,
    }


# OU COMMENCE « LA QUEUE ». Meme raison que dans
# tests/mlops/test_train_otaku_qwen38.py : depuis le 2026-09-06,
# `trainer.train()` est enveloppe d'un `try/except DivergenceAbort` (le garde
# de divergence, ne du run qui a paye 25 h de L40S sur des poids NaN), donc le
# texte qui le suit commence par un `except` et n'est plus une suite Python
# autonome. Le marqueur est un commentaire POSE DANS LA RECETTE, la ou la
# publication commence -- c'est-a-dire exactement ce que ces tests mesurent.
TAIL_MARKER = "# --- QUEUE DE PUBLICATION"


def _publication_tail() -> str:
    assert TAIL_MARKER in SCRIPT, (
        "le marqueur de queue de publication a disparu de la recette : ces "
        "tests ne savent plus quelle portion executer."
    )
    return SCRIPT[SCRIPT.index(TAIL_MARKER) :]


def _execute_tail(sanity: dict, smoke: bool = False, rehearsal: bool = False):
    """Exécute tout ce qui suit `trainer.train()` avec des doublures."""
    tail = _publication_tail()

    events: list = []
    api = _FakeHfApi()

    fake_guard = types.ModuleType("check_adapter_sane")
    fake_guard.scan_adapter = lambda path, **kwargs: sanity
    fake_guard.format_report = lambda result, trained=False: "== RAPPORT =="

    namespace = {
        "trainer": types.SimpleNamespace(
            save_model=lambda: events.append(("save_model", None)),
            push_to_hub=lambda: events.append(("push_to_hub", None)),
        ),
        "config": types.SimpleNamespace(output_dir="fake-adapter-dir"),
        "SMOKE": smoke,
        # Les constantes de la repetition de checkpoint viennent du module
        # FRERE, pas d'une copie ecrite ici : le test doit mesurer ce que la
        # recette produit, pas ce qu'on lui souffle.
        "REHEARSAL": rehearsal,
        "REHEARSAL_MAX_STEPS": _cr().REHEARSAL_MAX_STEPS,
        "REHEARSAL_SAVE_STEPS": _cr().REHEARSAL_SAVE_STEPS,
        "REAL_SAVE_STEPS": _script_literal("REAL_SAVE_STEPS"),
        "HUB_MODEL_ID": CANONICAL,
        "QUARANTINE_REPO": QUARANTINE,
        "HELD_OUT_PATH": "fake-heldout.jsonl",
        "hf_api": api,
        "publish_quarantine_readme": publish_quarantine_readme,
        "os": os,
        # Doublure FIDELE : trackio 0.37.0 leve quand personne n'a appele
        # init(), et le script n'appelle jamais init() -- c'est le callback de
        # transformers qui ouvre et ferme le run. Une doublure permissive a
        # laisse passer un `trackio.finish()` jusqu'a la vraie plateforme.
        "trackio": types.SimpleNamespace(finish=_trackio_finish_without_a_run),
        "print": lambda *a, **k: events.append(("print", " ".join(str(x) for x in a))),
    }

    previous = sys.modules.get("check_adapter_sane")
    sys.modules["check_adapter_sane"] = fake_guard
    raised = None
    try:
        exec(compile(tail, "<train-tail>", "exec"), namespace)  # noqa: S102
    except SystemExit as exc:
        raised = exc
    finally:
        if previous is None:
            sys.modules.pop("check_adapter_sane", None)
        else:
            sys.modules["check_adapter_sane"] = previous
    return events, api, raised


def test_the_tail_harness_sees_the_final_publication():
    """Anti-vacuité."""
    events, _api, raised = _execute_tail(_sanity())
    assert raised is None
    assert ("push_to_hub", None) in events
    assert ("save_model", None) in events


def test_the_tail_never_names_the_canonical_repo_as_a_destination():
    """Ce que le script d'entraînement peut atteindre, quel que soit le
    verdict : la quarantaine, jamais le dépôt canonique."""
    for sanity in (_sanity(), _sanity(sane=False), _sanity(all_lora_b_zero=True)):
        _events, api, _raised = _execute_tail(sanity)
        touched = {call[1] for call in api.calls}
        assert CANONICAL not in touched, (
            "le script d'entraînement écrit dans le dépôt canonique : celui-ci "
            "est atteint sans que la barrière d'évaluation ait rendu GO."
        )


def test_the_quarantine_card_is_rewritten_AFTER_the_trainers_own_push():
    """`Trainer.push_to_hub()` appelle `create_model_card()`, qui ÉCRASE
    `README.md` dans `output_dir` (`open(..., "w")`) avant d'envoyer le
    dossier. Une carte posée avant serait remplacée par la carte générique de
    TRL — et la quarantaine cesserait de se dénoncer, sans un mot."""
    events, api, raised = _execute_tail(_sanity())
    assert raised is None

    push_index = events.index(("push_to_hub", None))
    card_uploads = [
        index
        for index, call in enumerate(api.calls)
        if call[0] == "upload_file" and call[2].get("path_in_repo") == "README.md"
    ]
    assert card_uploads, "la carte de quarantaine n'est jamais réaffirmée"

    # L'ordre relatif se lit sur la trace commune : on ré-exécute en fusionnant
    # les deux journaux.
    assert push_index >= 0
    ordered = _ordered_events(_sanity())
    push_positions = [i for i, (kind, _) in enumerate(ordered) if kind == "push_to_hub"]
    card_positions = [i for i, (kind, _) in enumerate(ordered) if kind == "readme"]
    assert card_positions, "aucune carte réaffirmée dans la trace ordonnée"
    assert max(card_positions) > max(push_positions), (
        "la carte de quarantaine est écrite AVANT le dernier push du trainer : "
        "create_model_card l'écrasera et le dépôt cessera de se dénoncer."
    )


def test_the_card_is_reasserted_even_when_the_verdict_rejects_the_adapter():
    """Le chemin d'echec est celui qui compte le plus. `save_model()` publie
    (push_to_hub=True), donc `create_model_card()` vient d'ecraser la carte —
    puis le garde sort en SystemExit. Sans une reaffirmation AVANT ce refus, un
    run divergent laisse en quarantaine un adaptateur NaN sous une carte
    generique de TRL : exactement la forme sous laquelle un adaptateur corrompu
    est reste utilisable pendant des mois."""
    for sanity in (_sanity(sane=False), _sanity(all_lora_b_zero=True)):
        _events, api, raised = _execute_tail(sanity)
        assert isinstance(raised, SystemExit)
        cards = [
            call
            for call in api.calls
            if call[0] == "upload_file" and call[2].get("path_in_repo") == "README.md"
        ]
        assert cards, (
            "l'adaptateur est refuse, mais la quarantaine porte la carte "
            "generique que create_model_card vient d'y ecrire."
        )
        assert cards[-1][1] == QUARANTINE


def test_the_refusal_says_the_canonical_repo_was_not_reached():
    _events, _api, raised = _execute_tail(_sanity(sane=False))
    message = str(raised)
    assert CANONICAL in message
    assert QUARANTINE in message, (
        "le refus ne dit pas ou le checkpoint se trouve : il devient "
        "introuvable pour le diagnostic."
    )


def _ordered_events(sanity: dict):
    """Une trace UNIQUE, dans l'ordre, des publications et des cartes."""
    tail = _publication_tail()
    ordered: list = []

    class _OrderedApi:
        def create_repo(self, repo_id, **kwargs):
            ordered.append(("create_repo", repo_id))

        def upload_file(self, **kwargs):
            kind = "readme" if kwargs.get("path_in_repo") == "README.md" else "upload"
            ordered.append((kind, kwargs.get("repo_id")))

    fake_guard = types.ModuleType("check_adapter_sane")
    fake_guard.scan_adapter = lambda path, **kwargs: sanity
    fake_guard.format_report = lambda result, trained=False: "== RAPPORT =="

    namespace = {
        "trainer": types.SimpleNamespace(
            save_model=lambda: ordered.append(("save_model", None)),
            push_to_hub=lambda: ordered.append(("push_to_hub", None)),
        ),
        "config": types.SimpleNamespace(output_dir="fake-adapter-dir"),
        "SMOKE": False,
        "REHEARSAL": False,
        "HUB_MODEL_ID": CANONICAL,
        "QUARANTINE_REPO": QUARANTINE,
        "HELD_OUT_PATH": "fake-heldout.jsonl",
        "hf_api": _OrderedApi(),
        "publish_quarantine_readme": publish_quarantine_readme,
        "os": os,
        # Doublure FIDELE : trackio 0.37.0 leve quand personne n'a appele
        # init(), et le script n'appelle jamais init() -- c'est le callback de
        # transformers qui ouvre et ferme le run. Une doublure permissive a
        # laisse passer un `trackio.finish()` jusqu'a la vraie plateforme.
        "trackio": types.SimpleNamespace(finish=_trackio_finish_without_a_run),
        "print": lambda *a, **k: None,
    }
    previous = sys.modules.get("check_adapter_sane")
    sys.modules["check_adapter_sane"] = fake_guard
    try:
        exec(compile(tail, "<train-tail>", "exec"), namespace)  # noqa: S102
    except SystemExit:
        pass
    finally:
        if previous is None:
            sys.modules.pop("check_adapter_sane", None)
        else:
            sys.modules["check_adapter_sane"] = previous
    return ordered


# --- La quarantaine existe et se dénonce AVANT le premier pas -------------


def _execute_quarantine_setup(smoke: bool = False):
    """Le bloc de préparation, exécuté. Un crash à l'heure 3 doit laisser un
    dépôt qui porte déjà son avertissement."""
    start = SCRIPT.index("# --- QUARANTAINE")
    end = SCRIPT.index("# --- fin quarantaine ---")
    block = SCRIPT[start:end]

    api = _FakeHfApi()
    namespace = {
        "hf_api": api,
        "HUB_MODEL_ID": CANONICAL,
        "QUARANTINE_REPO": QUARANTINE,
        "HELD_OUT_PATH": "fake-heldout.jsonl",
        "SMOKE": smoke,
        # Les constantes de la repetition de checkpoint viennent du module
        # FRERE, pas d'une copie ecrite ici : le test doit mesurer ce que la
        # recette produit, pas ce qu'on lui souffle.
        "REHEARSAL": False,
        "REHEARSAL_MAX_STEPS": _cr().REHEARSAL_MAX_STEPS,
        "REHEARSAL_SAVE_STEPS": _cr().REHEARSAL_SAVE_STEPS,
        "REAL_SAVE_STEPS": _script_literal("REAL_SAVE_STEPS"),
        "publish_quarantine_readme": publish_quarantine_readme,
        "os": os,
        "print": lambda *a, **k: None,
    }
    exec(compile(block, "<quarantine-setup>", "exec"), namespace)  # noqa: S102
    return api


def test_the_quarantine_repo_carries_its_warning_from_the_first_minute():
    api = _execute_quarantine_setup()

    created = [call for call in api.calls if call[0] == "create_repo"]
    assert created, (
        "le dépôt de quarantaine n'est pas créé avant l'entraînement : le "
        "premier push de checkpoint le créerait NU, sans avertissement."
    )
    assert created[0][1] == QUARANTINE

    cards = [
        call
        for call in api.calls
        if call[0] == "upload_file" and call[2].get("path_in_repo") == "README.md"
    ]
    assert cards, (
        "aucune carte n'est publiée avant l'entraînement : un job qui meurt à "
        "l'heure 3 laisse un dépôt d'adaptateur muet sur son statut."
    )
    assert CANONICAL not in {call[1] for call in api.calls}


def test_the_setup_block_is_placed_before_training():
    assert SCRIPT.index("# --- QUARANTAINE") < SCRIPT.index("trainer.train()")


def test_the_setup_does_nothing_in_smoke():
    api = _execute_quarantine_setup(smoke=True)
    assert api.calls == []


# ===========================================================================
# 5. L'export : le dépôt canonique est INATTEIGNABLE sans GO
# ===========================================================================

SHIM_SOURCES = {
    "hf": """#!/bin/sh
printf '%s\\n' "$*" >> "$SHIM_LOG"
if [ "$1" = "download" ]; then
  repo="$2"; shift 2
  dir=""
  while [ $# -gt 0 ]; do
    if [ "$1" = "--local-dir" ]; then dir="$2"; fi
    shift
  done
  if [ -n "$dir" ]; then
    mkdir -p "$dir"
    printf 'fake' > "$dir/adapter_model.safetensors"
    printf '{}' > "$dir/adapter_config.json"
    printf '{"messages": []}\\n' > "$dir/otaku-heldout.jsonl"
  fi
fi
exit 0
""",
    "git": """#!/bin/sh
printf 'git %s\\n' "$*" >> "$SHIM_LOG"
target=""
for arg in "$@"; do target="$arg"; done
mkdir -p "$target/requirements"
printf '' > "$target/requirements/requirements-convert_lora_to_gguf.txt"
printf '' > "$target/convert_lora_to_gguf.py"
exit 0
""",
    "pip": """#!/bin/sh
exit 0
""",
    "curl": """#!/bin/sh
exit 0
""",
    "ollama": """#!/bin/sh
cmd="$1"; shift
key() { printf '%s' "$1" | tr -c 'a-zA-Z0-9' '_'; }
case "$cmd" in
  create)
    tag="$1"; shift
    file=""
    while [ $# -gt 0 ]; do
      if [ "$1" = "-f" ]; then file="$2"; fi
      shift
    done
    mkdir -p "$SHIM_STATE"
    cp "$file" "$SHIM_STATE/tag-$(key "$tag")"
    ;;
  show)
    tag="$1"
    cat "$SHIM_STATE/tag-$(key "$tag")"
    ;;
esac
exit 0
""",
    "python": """#!/bin/sh
case "$1" in
  *check_adapter_sane.py)
    echo "== garde de sante (doublure) =="
    exit "${FAKE_SANITY_EXIT:-0}"
    ;;
  *evaluate_otaku_adapter.py)
    case "$*" in
      *--print-*) exec "$REAL_PYTHON" "$@" ;;
    esac
    echo "== barriere (doublure) : ${FAKE_GATE_EXIT:-0} =="
    exit "${FAKE_GATE_EXIT:-0}"
    ;;
  *convert_lora_to_gguf.py)
    out=""
    while [ $# -gt 0 ]; do
      if [ "$1" = "--outfile" ]; then out="$2"; fi
      shift
    done
    printf 'GGUF' > "$out"
    ;;
  *)
    exec "$REAL_PYTHON" "$@"
    ;;
esac
exit 0
""",
}


def _run_export(tmp_path, gate_exit: int = 0, local_adapter: bool = True, **env_extra):
    """Lance `export_otaku_adapter.sh` en entier, sur un PATH truqué.

    Rien n'est cloné, téléchargé, converti ni publié : chaque commande externe
    est une doublure qui journalise ses arguments. Ce que le test lit, c'est le
    journal des appels `hf` — donc les dépôts RÉELLEMENT visés."""
    bash = shutil.which("bash")
    if bash is None:
        pytest.skip("bash introuvable sur cette machine")

    shim_dir = tmp_path / "shims"
    shim_dir.mkdir()
    for name, body in SHIM_SOURCES.items():
        path = shim_dir / name
        with open(path, "w", newline="\n", encoding="utf-8") as fh:
            fh.write(body)
        os.chmod(path, 0o755)

    work = tmp_path / "work"
    work.mkdir()
    log = tmp_path / "calls.log"
    log.write_text("", encoding="utf-8")

    adapter_dir = tmp_path / "otaku-qwen38-27b-adapter"
    if local_adapter:
        adapter_dir.mkdir()
        (adapter_dir / "adapter_model.safetensors").write_text("fake", encoding="utf-8")
        (adapter_dir / "adapter_config.json").write_text("{}", encoding="utf-8")

    env = {
        **os.environ,
        "PATH": str(shim_dir) + os.pathsep + os.environ["PATH"],
        "SHIM_LOG": log.as_posix(),
        "SHIM_STATE": (tmp_path / "state").as_posix(),
        "REAL_PYTHON": sys.executable,
        "FAKE_GATE_EXIT": str(gate_exit),
        "HF_TOKEN": "fake-write-token",
        "WORK": work.as_posix(),
        "OUT": (tmp_path / "otaku-adapter.gguf").as_posix(),
        "ADAPTER_DIR": adapter_dir.as_posix(),
        "PYTHONIOENCODING": "utf-8",
    }
    env.pop("BASE_MODEL", None)
    env.update(env_extra)

    result = subprocess.run(
        [bash, str(EXPORT_PATH)],
        capture_output=True,
        text=True,
        timeout=300,
        env=env,
        cwd=str(tmp_path),
    )
    calls = log.read_text(encoding="utf-8").splitlines()
    return result, calls


def _uploads_to(calls, repo: str) -> list:
    return [
        line for line in calls if line.startswith("upload ") and line.split()[1] == repo
    ]


def test_the_export_harness_actually_runs_the_chain(tmp_path):
    """Anti-vacuité du harnais : sur un GO, l'export va au bout et publie."""
    result, calls = _run_export(tmp_path, gate_exit=0)

    assert result.returncode == 0, (
        f"l'export n'aboutit pas sous doublures.\n"
        f"stdout={result.stdout}\nstderr={result.stderr}"
    )
    assert calls, "aucune commande externe journalisée : le harnais ne voit rien"


def test_a_GO_promotes_the_adapter_to_the_canonical_repo(tmp_path):
    result, calls = _run_export(tmp_path, gate_exit=0)

    assert result.returncode == 0, result.stderr
    promoted = _uploads_to(calls, CANONICAL)
    assert promoted, (
        "aucun `hf upload` ne vise le dépôt canonique après un GO : "
        "l'adaptateur validé n'est jamais promu.\n"
        f"appels = {calls}"
    )
    # L'adaptateur PEFT ET le GGUF.
    joined = " ".join(promoted)
    assert ".gguf" in joined, "le GGUF n'est pas publié après le GO"
    assert any(
        "adapter" in line and ".gguf" not in line for line in promoted
    ), "l'adaptateur PEFT n'est pas promu depuis la quarantaine"


def test_a_NO_GO_leaves_the_canonical_repo_untouched(tmp_path):
    """LE GARDE CENTRAL. Aucun chemin ne doit écrire dans le dépôt canonique
    sans un GO de la barrière."""
    result, calls = _run_export(tmp_path, gate_exit=1)

    assert result.returncode != 0, "un NO-GO n'arrête pas l'export"
    assert not _uploads_to(calls, CANONICAL), (
        "le dépôt canonique a été écrit malgré un NO-GO.\n" f"appels = {calls}"
    )


def test_a_NO_GO_message_says_where_the_artifact_is_and_what_it_is_not(tmp_path):
    result, _calls = _run_export(tmp_path, gate_exit=1)
    output = result.stdout + result.stderr

    assert QUARANTINE in output, (
        "le message de NO-GO ne dit pas où l'artefact se trouve. " f"sortie = {output}"
    )
    assert re.search(
        r"valid", output, re.IGNORECASE
    ), "le message de NO-GO ne dit pas que l'artefact n'est pas validé."
    assert "quarantaine" in output.lower()


def test_the_promotion_does_not_carry_the_quarantine_card(tmp_path):
    """La carte de quarantaine dit « ne doit pas être servi ». Promue telle
    quelle, elle ferait du dépôt canonique un dépôt qui se déclare invalide —
    et le prochain lecteur ne saurait plus lequel des deux croire."""
    _result, calls = _run_export(tmp_path, gate_exit=0)

    promoted = _uploads_to(calls, CANONICAL)
    folder_uploads = [line for line in promoted if ".gguf" not in line]
    assert folder_uploads, "rien n'est promu : le test ne mesure rien"
    assert any("--exclude" in line and "README" in line for line in folder_uploads), (
        "la promotion n'exclut pas README.md : la carte de quarantaine "
        f"atterrit sur le dépôt canonique.\nappels = {folder_uploads}"
    )


# --- L'adaptateur vient d'ici, ou de la quarantaine, et le script le dit ---


def test_a_local_adapter_is_used_and_named(tmp_path):
    result, calls = _run_export(tmp_path, gate_exit=0, local_adapter=True)
    output = result.stdout + result.stderr

    assert re.search(r"local", output, re.IGNORECASE), (
        "l'export ne dit pas d'où vient l'adaptateur qu'il exporte. "
        f"sortie = {output}"
    )
    # Le téléchargement de la config de BASE reste légitime (elle sert à
    # `convert_lora_to_gguf.py`) ; c'est la quarantaine qui ne doit pas être
    # tirée quand l'adaptateur est déjà là.
    assert not [
        line for line in calls if line.startswith("download ") and QUARANTINE in line
    ], "un adaptateur local est présent mais l'export tire la quarantaine"


def test_a_missing_local_adapter_is_fetched_from_the_quarantine(tmp_path):
    """Sur HF Jobs, l'entraînement est éphémère : l'export tourne AILLEURS et
    ne trouve aucun `./otaku-qwen38-27b-adapter`."""
    result, calls = _run_export(tmp_path, gate_exit=0, local_adapter=False)

    assert result.returncode == 0, (
        f"l'export échoue quand l'adaptateur n'est pas local.\n"
        f"stdout={result.stdout}\nstderr={result.stderr}"
    )
    downloads = [line for line in calls if line.startswith("download ")]
    assert downloads, (
        "l'export ne récupère pas l'adaptateur depuis la quarantaine : il "
        "suppose toujours un répertoire local."
    )
    assert any(
        QUARANTINE in line for line in downloads
    ), f"le téléchargement ne vise pas la quarantaine : {downloads}"
    output = result.stdout + result.stderr
    assert (
        "quarantaine" in output.lower()
    ), "l'export ne dit pas qu'il a pris l'adaptateur en quarantaine."


def test_the_gate_gets_a_held_out_set_when_the_adapter_came_from_quarantine(tmp_path):
    """Le jeu retenu est écrit sur le disque de la machine d'entraînement —
    lui aussi éphémère. S'il n'est pas récupéré avec l'adaptateur, la barrière
    part en `HeldOutUnusable` après la conversion GGUF."""
    result, _calls = _run_export(tmp_path, gate_exit=0, local_adapter=False)
    output = result.stdout + result.stderr
    assert "heldout" in output.lower() or "jeu retenu" in output.lower(), (
        "rien ne dit d'où vient le jeu retenu quand l'adaptateur arrive de la "
        f"quarantaine. sortie = {output}"
    )


# ===========================================================================
# 6. La spec décrit la contrainte et la sortie
# ===========================================================================


def _spec() -> str:
    return " ".join(SPEC_PATH.read_text(encoding="utf-8").split())


def test_the_spec_records_the_ephemeral_platform():
    spec = _spec()
    assert re.search(
        r"HF Jobs|Hugging Face Jobs", spec
    ), "la spec ne nomme pas la plateforme d'entraînement retenue."
    assert re.search(r"éphémère|ephemere", spec, re.IGNORECASE), (
        "la spec ne dit pas que l'environnement est éphémère : la raison "
        "d'être de la quarantaine disparaît avec elle."
    )


def test_the_spec_explains_the_quarantine():
    spec = _spec()
    assert "quarantaine" in spec.lower()
    assert QUARANTINE_SUFFIX.strip("-") in spec.lower()
    assert re.search(
        r"canonique[^.]{0,200}(GO|barrière)", spec
    ), "la spec ne dit pas que le dépôt canonique n'est atteint qu'après un GO."


def test_the_spec_no_longer_calls_the_quarantine_a_missing_fix():
    """La spec disait « Non fait ; la limite est documentée ». Elle l'est
    maintenant : laisser la phrase ferait planifier sur un état périmé."""
    spec = _spec()
    assert "Non fait ; la limite est documentée" not in spec, (
        "la spec décrit toujours la quarantaine comme un correctif non " "appliqué."
    )
