"""La pile que le job resout, et le lien entre ce qui est epingle et ce qui a
ete mesure.

CE QUE CE FICHIER EXISTE POUR EMPECHER.
Le bloc PEP 723 du point d'entree disait `trl>=0.20`, sans borne haute. `uv`
resout donc la DERNIERE version publiee, un nombre qui change tout seul entre
deux lancements. Le run de fumee du 2026-09-01 est mort sur
`SFTConfig.__init__() got an unexpected keyword argument 'warmup_ratio'` :
`transformers` 5.x a fondu `warmup_ratio` dans `warmup_steps`, et la recette
avait ete ecrite contre 4.57. Deux sauts de version MAJEURE separaient la pile
locale de la pile du job.

Un plancher sans plafond, sur un entrainement de 25 h, ce n'est pas de la
souplesse : c'est une recette differente a chaque lancement, et une facture
GPU qui paie la difference.

CE QU'UN EPINGLAGE STRICT GARDE, ET CE QU'IL NE GARDE PAS.
Il garde la REPRODUCTIBILITE : le run relance dans trois mois execute la meme
recette. Il garde surtout la VALIDITE DES FAITS PORTEURS -- cinq
comportements de `transformers` et de `trl` fondent des decisions de la
recette (quel depot recoit les checkpoints, quand le garde de sante
s'execute, si le `BitsAndBytesConfig` passe sert a quelque chose, et d'ou le
tokenizer tire sa permission de code distant). Ces faits ont ete mesures
sur une pile precise ; desserrer l'epinglage, c'est garder les decisions en
perdant les mesures qui les justifiaient.

Il ne garde PAS que les faits soient encore vrais : c'est le role de
`scripts/deploy/huggingface/verify_job_stack.py`, qui les re-mesure sur la
pile REELLE pour le prix d'un job CPU. Ce fichier-ci garde le lien entre les
deux : les versions epinglees sont celles que le manifeste dit avoir mesurees,
et la sonde tourne sur cette pile-la.
"""

import ast
import json
import pathlib
import re

from tests.deploy.test_hf_job_entrypoint import (
    _pep723_dependencies,
    _requirement_name,
)

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
HF_DIR = REPO_ROOT / "scripts" / "deploy" / "huggingface"
ENTRYPOINT = HF_DIR / "hf_job_entrypoint.py"
PROBE = HF_DIR / "verify_job_stack.py"
MANIFEST = HF_DIR / "job_stack.json"
RECIPE = REPO_ROOT / "scripts" / "training" / "train_otaku_qwen38.py"

EXACT_PIN = re.compile(r"^[A-Za-z0-9._-]+==\d+(\.\d+)*$")


def _manifest() -> dict:
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def _pins(path: pathlib.Path) -> dict:
    """{nom normalise: version} du bloc PEP 723 de `path`."""
    pins = {}
    for spec in _pep723_dependencies(path):
        name, _, version = spec.partition("==")
        pins[_requirement_name(name)] = version
    return pins


# --- L'epinglage lui-meme --------------------------------------------------


def test_every_job_dependency_is_pinned_to_an_exact_version():
    """Un plancher (`>=`) laisse uv resoudre la derniere version publiee. Le
    job d'aujourd'hui et celui de dans trois mois n'executeraient alors pas la
    meme recette, et personne ne le verrait dans le depot."""
    loose = sorted(
        spec for spec in _pep723_dependencies(ENTRYPOINT) if not EXACT_PIN.match(spec)
    )
    assert not loose, (
        f"dependances non epinglees dans {ENTRYPOINT.name} : {loose}. `uv` y "
        "resoudra la derniere version publiee, donc une pile qui change entre "
        "deux lancements de 25 h."
    )


def test_the_recipe_pins_the_same_stack_as_the_entrypoint():
    """`train_otaku_qwen38.py` porte son propre bloc PEP 723 : il est inerte
    sur HF Jobs (uv lit celui du fichier LANCE) mais actif pour un
    `uv run scripts/training/train_otaku_qwen38.py` local. Deux blocs qui
    divergent, ce sont deux piles -- et le run local cesse de repeter le run
    du job."""
    assert _pins(RECIPE) == _pins(ENTRYPOINT), (
        "le bloc PEP 723 de la recette resout une autre pile que celui du "
        f"point d'entree.\nrecette      : {_pins(RECIPE)}\n"
        f"point d'entree : {_pins(ENTRYPOINT)}"
    )


def test_the_probe_runs_on_the_stack_it_claims_to_measure():
    """La sonde qui re-mesure les faits porteurs doit tourner sur la pile
    EPINGLEE. Sur une autre, elle mesurerait un environnement que le job ne
    verra jamais -- exactement le defaut qu'elle existe pour corriger."""
    assert _pins(PROBE) == _pins(ENTRYPOINT), (
        "la sonde n'epingle pas la pile du job.\n"
        f"sonde          : {_pins(PROBE)}\npoint d'entree : {_pins(ENTRYPOINT)}"
    )


def test_the_pins_are_the_versions_the_manifest_says_were_measured():
    """Le manifeste enregistre CE QUI A ETE MESURE, et sur quoi. Bouger un
    pin sans re-mesurer casse ici : le depot cesserait de savoir si les faits
    porteurs valent encore."""
    assert _pins(ENTRYPOINT) == _manifest()["versions"], (
        "les versions epinglees ne sont plus celles du manifeste. Relancer "
        "scripts/deploy/huggingface/verify_job_stack.py sur la nouvelle pile "
        "et reporter son verdict dans job_stack.json AVANT de bouger le pin."
    )


def test_the_probe_embeds_the_same_pins_as_the_manifest():
    """La sonde est televersee SEULE (`hf jobs uv run` n'envoie qu'un fichier)
    : elle ne peut pas lire le manifeste a l'execution. Elle en porte donc une
    copie, et ce test est le seul endroit ou les deux se croisent."""
    embedded = _probe_literal("PINNED")
    assert embedded == _manifest()["versions"], (
        "la sonde et le manifeste ne decrivent pas la meme pile.\n"
        f"sonde     : {embedded}\nmanifeste : {_manifest()['versions']}"
    )


def test_the_probe_is_pure_ascii():
    """La sonde se lance par `hf jobs uv run`, donc elle subit exactement la
    meme lecture que le point d'entree : `open(path, "r")` sans encodage, dans
    la locale du poste (cp1252 ici). Un accent y serait decode en Latin-1
    etendu puis re-encode en UTF-8, et le job recevrait un fichier different
    de celui du depot -- sans la moindre erreur. Meme garde que
    test_the_entrypoint_is_pure_ascii, pour la meme raison."""
    offending = [
        (offset, byte) for offset, byte in enumerate(PROBE.read_bytes()) if byte > 127
    ]
    assert not offending, (
        f"{len(offending)} octet(s) non-ASCII dans {PROBE.name}, premier a "
        f"l'offset {offending[0][0]}."
    )


# --- Le lien entre les faits enregistres et ce qui les re-mesure -----------


def _probe_literal(name: str):
    """La valeur d'une affectation litterale de la sonde, lue dans son AST.

    On ne l'IMPORTE pas : la sonde importe trl/transformers en tete de ses
    fonctions et n'a rien a faire dans le processus de test."""
    tree = ast.parse(PROBE.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            getattr(target, "id", None) == name for target in node.targets
        ):
            return ast.literal_eval(node.value)
    raise AssertionError(f"{name} introuvable dans {PROBE.name}")


def test_the_probe_remeasures_every_fact_the_manifest_records():
    """Un fait enregistre qu'aucune sonde ne re-mesure n'est une affirmation,
    pas une mesure. Il vieillirait en silence dans le manifeste pendant que la
    pile bouge sous lui."""
    recorded = set(_manifest()["facts"])
    probed = set(_probe_literal("FACTS"))
    assert recorded == probed, (
        "des faits ne sont pas re-mesurables (ou la sonde mesure des faits que "
        f"le manifeste n'enregistre pas).\nmanifeste seul : {sorted(recorded - probed)}"
        f"\nsonde seule    : {sorted(probed - recorded)}"
    )


def test_each_recorded_fact_carries_the_evidence_that_is_searched_for():
    """Le manifeste garde l'EXTRAIT sur lequel le fait a ete lu, pas un
    resume. Un resume ne peut pas etre re-cherche dans une source ; un extrait
    si, et c'est ce que fait la sonde."""
    facts = _manifest()["facts"]
    probe_facts = _probe_literal("FACTS")
    for key, fact in facts.items():
        assert fact.get("evidence"), f"le fait {key!r} n'a aucun extrait a rechercher"
        assert fact["evidence"] == probe_facts[key]["evidence"], (
            f"l'extrait du fait {key!r} differe entre le manifeste et la "
            "sonde : l'un des deux mesure autre chose."
        )


# --- L'inventaire des appels ne peut pas prendre du retard sur la recette --
#
# La sonde ne peut pas lire le depot (`hf jobs uv run` ne televerse qu'un
# fichier) : elle porte donc la liste des arguments que la recette passe,
# ecrite a la main. Une liste ecrite a la main qui n'est confrontee a rien
# devient fausse en silence -- et une sonde qui verifie des arguments que
# personne ne passe plus est un garde qui ne garde rien.
#
# Ce test est le seul endroit ou l'inventaire rencontre le code reel.

# nom d'appel dans le code -> entree de CALL_SITES. Un nom sans point matche
# n'importe quel receveur (`hf_api.upload_file` comme `api.upload_file`) ; un
# nom pointe doit matcher exactement.
CALL_SITE_SOURCES = {
    "SFTConfig": "trl:SFTConfig",
    "LoraConfig": "peft:LoraConfig",
    "SFTTrainer": "trl:SFTTrainer",
    "BitsAndBytesConfig": "transformers:BitsAndBytesConfig",
    "load_dataset": "datasets:load_dataset",
    "dataset.map": "datasets:Dataset.map",
    "dataset.train_test_split": "datasets:Dataset.train_test_split",
    "AutoConfig.from_pretrained": "transformers:AutoConfig.from_pretrained",
    "HfApi": "huggingface_hub:HfApi",
    "create_repo": "huggingface_hub:HfApi.create_repo",
    "upload_file": "huggingface_hub:HfApi.upload_file",
    # Le point d'entree appelle `snapshot_download` par une indirection
    # (`downloader`) pour rester testable sous doublure : c'est ce site-la qui
    # porte les arguments.
    "downloader": "huggingface_hub:snapshot_download",
}

# Les fichiers que le job execute vraiment : la recette et ses modules
# freres qui appellent la pile, plus le point d'entree.
CALL_SITE_FILES = (
    RECIPE,
    REPO_ROOT / "scripts" / "training" / "base_quantization.py",
    REPO_ROOT / "scripts" / "training" / "hub_repos.py",
    ENTRYPOINT,
)


def _kwargs_by_call_site() -> dict:
    found = {}
    for path in CALL_SITE_FILES:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            name = _callee_name(node.func)
            for pattern, spec in CALL_SITE_SOURCES.items():
                matches = (
                    name == pattern
                    if "." in pattern
                    else name == pattern or name.endswith("." + pattern)
                )
                if matches:
                    found.setdefault(spec, set()).update(
                        kw.arg for kw in node.keywords if kw.arg
                    )
    return found


def test_the_probe_checks_exactly_the_arguments_the_code_really_passes():
    """Anti-vacuite ET anti-retard. Un argument ajoute a la recette et absent
    de l'inventaire ne serait jamais confronte a la pile epinglee -- c'est le
    scenario exact de `warmup_ratio`. Un argument qui reste dans l'inventaire
    alors que la recette ne le passe plus fait verifier du vide."""
    inventory = {
        spec: set(names) for spec, names in _probe_literal("CALL_SITES").items()
    }
    real = _kwargs_by_call_site()

    assert set(inventory) == set(real), (
        "l'inventaire de la sonde ne couvre pas les memes appels que le code.\n"
        f"inventaire seul : {sorted(set(inventory) - set(real))}\n"
        f"code seul       : {sorted(set(real) - set(inventory))}"
    )
    divergent = {
        spec: {
            "passes par le code, absent de l'inventaire": sorted(
                real[spec] - inventory[spec]
            ),
            "dans l'inventaire, plus passe": sorted(inventory[spec] - real[spec]),
        }
        for spec in sorted(inventory)
        if inventory[spec] != real[spec]
    }
    assert (
        not divergent
    ), f"la sonde ne verifie pas les arguments reellement passes : {divergent}"


# --- Ce que la sonde EXECUTE, et ce que la recette lui a demande de mesurer -
#
# `check_call_sites` prouve qu'un argument EXISTE. Il ne prouve pas qu'il
# veuille encore dire la meme chose. `warmup_steps=0.1` est le seul argument
# de la recette dont une SEMANTIQUE est porteuse : sur transformers 5.x, une
# valeur < 1 est un ratio ; si cette branche disparaissait, 0.1 retomberait
# sur int(0.1) == 0 -- aucune montee de LR, aucune erreur, aucun mot dans le
# log. Un argument accepte mais reinterprete est precisement ce qu'un test
# d'existence laisse passer.

# Les verifications STRUCTURELLES de la sonde : elles regardent l'inventaire
# et les versions, pas un comportement. Elles n'ont donc rien a enregistrer
# dans le manifeste. Tout le reste est une mesure de comportement, et doit y
# etre enregistre.
STRUCTURAL_CHECKS = {"check_versions", "check_facts", "check_call_sites"}


def _probe_checks_called_by_main() -> set:
    """Les fonctions `check_*` que `main()` lance vraiment.

    On lit les APPELS de main(), pas les `def` du fichier : une fonction de
    verification definie mais jamais appelee ne mesure rien, et ce test ne
    doit pas la compter comme une garantie."""
    tree = ast.parse(PROBE.read_text(encoding="utf-8"))
    main_node = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "main"
    )
    return {
        name
        for node in ast.walk(main_node)
        if isinstance(node, ast.Call)
        and (name := _callee_name(node.func)).startswith("check_")
    }


def test_the_manifest_records_every_behaviour_the_probe_executes():
    """Un comportement mesure que le manifeste n'enregistre pas est une
    mesure que personne ne peut relire ; une entree du manifeste que la sonde
    n'execute plus est une garantie qui a disparu sans bruit. Les deux sens
    comptent."""
    executed = _probe_checks_called_by_main() - STRUCTURAL_CHECKS
    recorded = set(_manifest()["executed_checks"])
    assert executed == recorded, (
        "le manifeste et la sonde ne s'accordent pas sur les comportements "
        f"mesures.\nexecute, non enregistre : {sorted(executed - recorded)}\n"
        f"enregistre, plus execute : {sorted(recorded - executed)}"
    )


def test_the_probe_measures_the_warmup_value_the_recipe_actually_passes():
    """La sonde ne peut pas lire le depot : elle porte une COPIE de la valeur
    que la recette passe. Une copie qu'on ne confronte a rien derive -- et la
    sonde validerait alors la semantique d'un nombre que la recette ne passe
    plus. C'est ici, et seulement ici, que les deux se croisent."""
    tree = ast.parse(RECIPE.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and _callee_name(node.func) == "SFTConfig":
            passed = {
                kw.arg: kw.value for kw in node.keywords if kw.arg == "warmup_steps"
            }
            break
    else:
        raise AssertionError("aucun appel a SFTConfig(...) dans la recette")

    assert passed, (
        "la recette ne passe plus `warmup_steps` a SFTConfig : la sonde "
        "mesurerait la semantique d'un argument que personne n'utilise."
    )
    assert ast.literal_eval(passed["warmup_steps"]) == _probe_literal("WARMUP_STEPS"), (
        "la sonde mesure un warmup different de celui que la recette passe.\n"
        f"recette : {ast.literal_eval(passed['warmup_steps'])}\n"
        f"sonde   : {_probe_literal('WARMUP_STEPS')}"
    )


# --- Ce que la pile epinglee REFUSE ----------------------------------------


def _recipe_call_kwargs(callee: str) -> set:
    """Les noms des arguments nommes passes a `callee` dans la recette."""
    tree = ast.parse(RECIPE.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and _callee_name(node.func) == callee:
            return {kw.arg for kw in node.keywords if kw.arg}
    raise AssertionError(f"aucun appel a {callee}(...) dans {RECIPE.name}")


def _callee_name(func) -> str:
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return f"{_callee_name(func.value)}.{func.attr}"
    return ""


def test_the_recipe_passes_no_argument_the_pinned_stack_rejects():
    """`warmup_ratio` a tue le run de fumee. Le manifeste garde la liste des
    arguments que la pile epinglee REFUSE, mesuree sur elle ; la recette ne
    doit en porter aucun. Un TypeError de config tombe tot, mais apres le pull
    de 22,4 Go du checkpoint de depart."""
    rejected = set(_manifest()["rejected_sft_config_kwargs"])
    assert rejected, (
        "aucun argument refuse n'est enregistre : ce garde ne peut plus "
        "echouer. La mesure du 2026-09-01 en a trouve un."
    )
    passed = _recipe_call_kwargs("SFTConfig")
    offending = sorted(passed & rejected)
    assert not offending, (
        f"la recette passe a SFTConfig des arguments que trl "
        f"{_manifest()['versions']['trl']} / transformers "
        f"{_manifest()['versions']['transformers']} refusent : {offending}."
    )


# --- Les pins qu'AUCUN `import` du depot ne justifie -----------------------
#
# Le run de fumee du 2026-09-02 est mort sur L40S, apres le chargement du
# modele, sur :
#
#     ImportError: Qwen3VLVideoProcessor requires the Torchvision library
#     but it was not found in your environment.
#
# Chaine d'appel : SFTTrainer -> AutoProcessor.from_pretrained ->
# _get_arguments_from_pretrained -> video_processing_auto ->
# Qwen3VLVideoProcessor. La base est MULTIMODALE, donc AutoProcessor
# instancie un processeur VIDEO meme pour un SFT purement textuel.
#
# `torchvision` n'apparait donc dans AUCUN `import` du depot -- et c'est
# precisement ce qui la met en danger. Quelqu'un qui greppe `import
# torchvision`, ne trouve rien et nettoie l'epinglage laisse la suite
# entierement verte : les gardes d'egalite ci-dessus se contentent que les
# quatre declarations DISENT LA MEME CHOSE, y compris quand elles disent
# toutes la meme absence. Le job, lui, remourrait apres le chargement du
# modele -- c'est-a-dire apres le pull des poids de depart.
#
# Deux autres pins sont dans le meme cas (`accelerate`, `bitsandbytes`) :
# des backends que la recette pilote par des objets de config sans jamais
# les importer. Le garde ci-dessous est donc ecrit sur la CATEGORIE, pas sur
# un nom : toute dependance epinglee que personne n'importe doit porter sa
# raison, et toute raison qui subsiste alors que la dependance a gagne un
# `import` doit disparaitre.

JOB_CODE_FILES = tuple(sorted((REPO_ROOT / "scripts" / "training").glob("*.py"))) + (
    ENTRYPOINT,
)

# nom de distribution -> nom de module importable, quand les deux different.
IMPORT_NAMES = {"huggingface-hub": "huggingface_hub"}


def _modules_the_job_code_imports() -> set:
    """Les modules de premier niveau importes par le code que le job execute."""
    imported = set()
    for path in JOB_CODE_FILES:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                imported.add(node.module.split(".")[0])
    return imported


def _pins_no_import_justifies() -> set:
    imported = _modules_the_job_code_imports()
    return {
        name
        for name in _pins(ENTRYPOINT)
        if IMPORT_NAMES.get(name, name.replace("-", "_")) not in imported
    }


def _pep723_comment_prose(path: pathlib.Path) -> str:
    """Les lignes de COMMENTAIRE du bloc PEP 723, specs exclues.

    On retire les lignes qui portent un spec entre guillemets : le nom d'une
    dependance n'y compte pas comme une explication de sa presence."""
    block = re.search(
        r"# /// script\n(.*?)# ///", path.read_text(encoding="utf-8"), re.S
    )
    assert block, f"aucun bloc PEP 723 dans {path.name}"
    return "\n".join(line for line in block.group(1).splitlines() if '"' not in line)


def test_the_video_processor_pin_is_declared_everywhere_the_stack_is():
    """Presence, pas seulement coherence. Les gardes d'egalite acceptent
    sans broncher que les quatre declarations perdent `torchvision` ENSEMBLE
    -- le nettoyage le plus probable, puisque aucun `import` ne la reclame."""
    everywhere = {
        "point d'entree": _pins(ENTRYPOINT),
        "recette": _pins(RECIPE),
        "sonde": _pins(PROBE),
        "manifeste": _manifest()["versions"],
    }
    missing = sorted(
        where for where, pins in everywhere.items() if "torchvision" not in pins
    )
    assert not missing, (
        f"`torchvision` absente de : {missing}. Sans elle, AutoProcessor tire "
        "Qwen3VLVideoProcessor et le job meurt en ImportError APRES le "
        "chargement des poids de depart (mesure sur L40S le 2026-09-02)."
    )
    versions = {pins["torchvision"] for pins in everywhere.values()}
    assert (
        len(versions) == 1
    ), f"`torchvision` epinglee a plusieurs versions : {versions}"


def test_every_pin_that_no_import_justifies_is_explained_in_the_manifest():
    """Une dependance qu'aucun `import` ne reclame n'a que sa raison ecrite
    pour la proteger. Les deux sens comptent : une raison qui survit a
    l'apparition d'un `import` est une explication perimee, et le depot
    cesserait de savoir laquelle de ses lignes est encore invisible."""
    explained = _manifest().get("pins_no_import_justifies", {})
    assert set(explained) == _pins_no_import_justifies(), (
        "le manifeste et le code ne s'accordent pas sur les pins qu'aucun "
        "`import` ne justifie.\n"
        f"epinglee sans import, non expliquee : {sorted(_pins_no_import_justifies() - set(explained))}\n"
        f"expliquee alors qu'un import la reclame : {sorted(set(explained) - _pins_no_import_justifies())}"
    )
    empty = sorted(name for name, why in explained.items() if not (why or "").strip())
    assert not empty, f"raison vide pour : {empty}"


def test_the_video_processor_reason_names_the_chain_that_makes_it_necessary():
    """Une raison qui dit seulement 'necessaire' ne survit pas au prochain
    nettoyage : elle ne permet pas de VERIFIER. Celle-ci doit nommer les
    trois maillons mesures -- la base multimodale, l'AutoProcessor qui tire
    un processeur video, et le fait que l'entrainement est purement textuel
    -- a la fois dans le manifeste et dans le bloc que la personne qui
    supprime la ligne a sous les yeux."""
    anchors = ("autoprocessor", "video", "text")
    reason = _manifest()["pins_no_import_justifies"]["torchvision"].lower()
    assert all(
        anchor in reason for anchor in anchors
    ), f"la raison du manifeste ne nomme pas la chaine mesuree : {reason!r}"
    for path in (ENTRYPOINT, RECIPE, PROBE):
        prose = _pep723_comment_prose(path).lower()
        assert "torchvision" in prose, (
            f"le bloc PEP 723 de {path.name} epingle `torchvision` sans un mot "
            "sur sa raison d'etre, alors qu'aucun `import` ne la reclame."
        )
        assert all(anchor in prose for anchor in anchors), (
            f"le commentaire de {path.name} ne nomme pas la chaine mesuree "
            f"(manquant : {[a for a in anchors if a not in prose]})."
        )


# --- La granularite de sauvegarde, reliee au TEMPS et non au nombre de pas --
#
# Le run reel du 2026-09-03 est mort a 7 h 18 en emportant TOUT : depot de
# quarantaine modifie pour la derniere fois a l'instant du demarrage, trois
# fichiers, 0,6 Mo, aucun checkpoint. La courbe etait pourtant saine
# (4,229 -> 2,732 -> 1,522 -> 0,8416 -> 0,6916).
#
# La cause n'est pas la panne qui a tue le run, c'est la granularite :
# `save_steps=250` a ~102 s le pas place le PREMIER checkpoint a ~7,1 h. Un
# run qui meurt avant sa huitieme heure n'a donc rien a montrer, quelle que
# soit la panne. Une revue avait chiffre le risque a « ~40 % du run » et il
# avait ete accepte -- a 102 secondes le pas, 250 pas ne sont pas une
# granularite, c'est un pari.
#
# `save_steps` est un nombre de PAS ; ce qu'on perd est un TEMPS. Rien dans la
# suite ne reliait les deux, donc rien n'empechait de remettre 250. Ce garde
# est ce lien, et il lit le debit MESURE dans le manifeste plutot qu'un
# nombre ecrit ici.

# Ce qu'on accepte de reperdre au pire, en secondes de GPU payees. Ce n'est
# pas une mesure, c'est une DECISION : 90 minutes sur un run de ~35 h, soit
# ~4 % du parcours. Elle se relit, elle se discute, mais elle ne doit pas se
# franchir en silence.
ACCEPTABLE_LOSS_SECONDS = 90 * 60


def _recipe_sft_kwarg(name: str):
    """La valeur que `SFTConfig(...)` prend SUR LE RUN REEL.

    `save_steps` et `max_steps` sont des expressions depuis que la repetition
    de checkpoint existe : un `literal_eval` y echouerait. On evalue donc la
    branche du run reel -- c'est celle qui paie les 35 heures."""
    return _sft_kwarg_under(name)


def test_the_manifest_records_the_measured_step_duration_with_its_provenance():
    """Un debit sans provenance ne se re-verifie pas, et le garde ci-dessous
    en depend entierement. S'il devenait un nombre sans origine, la
    granularite de sauvegarde reposerait a nouveau sur une opinion."""
    throughput = _manifest().get("measured_throughput")
    assert throughput, (
        "le manifeste n'enregistre aucun debit mesure : le garde de "
        "granularite ci-dessous n'aurait plus rien a lire."
    )
    assert throughput.get("seconds_per_step", 0) > 0
    for field in ("flavor", "measured_at", "how"):
        assert str(
            throughput.get(field, "")
        ).strip(), f"le debit mesure ne dit pas {field!r} : il redevient une opinion."


def test_the_save_granularity_costs_less_than_the_accepted_loss():
    """`save_steps` compte des PAS ; ce qu'un crash coute est un TEMPS. Ce
    garde est le seul endroit ou les deux se rencontrent.

    Il tombe si quelqu'un remet 250 -- ce qui, au debit mesure, replace le
    premier checkpoint a ~7,1 h et reproduit exactement la perte du
    2026-09-03."""
    seconds_per_step = _manifest()["measured_throughput"]["seconds_per_step"]
    save_steps = _recipe_sft_kwarg("save_steps")
    worst_case = save_steps * seconds_per_step

    assert worst_case <= ACCEPTABLE_LOSS_SECONDS, (
        f"save_steps={save_steps} a {seconds_per_step} s le pas expose "
        f"{worst_case / 3600:.1f} h de GPU payees, au-dela des "
        f"{ACCEPTABLE_LOSS_SECONDS / 3600:.1f} h acceptees. Le run du "
        "2026-09-03 est mort a 7 h 18 sans un seul checkpoint pour cette "
        "raison exacte."
    )


def test_the_first_checkpoint_lands_before_the_run_can_plausibly_die():
    """Anti-vacuite du garde ci-dessus, et la mesure qui compte vraiment : ce
    n'est pas la perte MOYENNE qui a coute 7 h 18, c'est la date du PREMIER
    checkpoint. Un `save_steps` conforme mais un `save_strategy` qui ne
    sauvegarde plus par pas rendrait le garde precedent vrai et sans effet."""
    assert _recipe_sft_kwarg("save_strategy") == "steps", (
        "la sauvegarde n'est plus declenchee par pas : `save_steps` ne "
        "commande plus rien et le garde precedent mesure du vide."
    )
    seconds_per_step = _manifest()["measured_throughput"]["seconds_per_step"]
    first = _recipe_sft_kwarg("save_steps") * seconds_per_step
    assert first <= ACCEPTABLE_LOSS_SECONDS, (
        f"le premier checkpoint tombe a {first / 3600:.1f} h : tout crash "
        "avant cette heure-la ne laisse aucun artefact."
    )


# --- trackio est parti, et rien ne doit le ramener par la bande -------------
#
# Le run reel est mort dans `trackio/deploy.py::sync` -> `export_for_static_space`
# -> `_write_parquet_rows` :
#
#     pyarrow.lib.ArrowNotImplementedError: Cannot write struct type
#     'rank_pattern' with no child field to Parquet.
#
# trackio synchronise periodiquement vers un espace statique et serialise la
# config du run en Parquet. La `LoraConfig` de PEFT porte `rank_pattern`, un
# dict VIDE, que pyarrow ne sait pas ecrire. La donnee n'est pas la notre, le
# chemin non plus, et il tue un run de 35 h a la septieme heure.
#
# Les metriques sont deja dans les logs du job -- c'est de la qu'a ete lue la
# courbe. Le tableau de bord ne valait pas ce chemin-la.


def test_nothing_in_the_job_path_depends_on_trackio_any_more():
    """Coherence COMPLETE, comme pour n'importe quel autre pin : la recette,
    les trois blocs PEP 723, la copie que porte la sonde, et les trois
    endroits du manifeste. Une seule survivance suffirait a reinstaller le
    paquet dans le job, donc a remettre le callback -- donc la sync."""
    survivors = {}

    # L'AST, pas le texte : le COMMENTAIRE qui explique le retrait doit
    # pouvoir nommer trackio. Interdire la chaine ferait rougir une recette
    # correcte et forcerait a effacer la raison -- le defaut exact que
    # verify_job_stack.py a eu le 2026-09-02 et que le garde de duree a
    # failli reproduire le 2026-09-03.
    tree = ast.parse(RECIPE.read_text(encoding="utf-8"))
    live = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            live += [a.name for a in node.names if "trackio" in a.name.lower()]
        elif isinstance(node, ast.ImportFrom) and node.module:
            if "trackio" in node.module.lower():
                live.append(node.module)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if "trackio" in node.value.lower():
                live.append(node.value)
    if live:
        survivors["recette (code, hors commentaires)"] = live

    for path in (ENTRYPOINT, RECIPE, PROBE):
        if any("trackio" in spec.lower() for spec in _pins(path)):
            survivors.setdefault("blocs PEP 723", []).append(path.name)

    if "trackio" in _probe_literal("PINNED"):
        survivors["sonde PINNED"] = True

    manifest = _manifest()
    for key in ("versions", "pins_no_import_justifies", "executed_checks"):
        found = [name for name in manifest.get(key, {}) if "trackio" in name.lower()]
        if found:
            survivors.setdefault("manifeste", {})[key] = found

    assert not survivors, (
        f"trackio survit quelque part : {survivors}. Une seule survivance le "
        "reinstalle dans le job, donc rebranche TrackioCallback, donc la "
        "synchronisation qui a tue le run du 2026-09-03 a sa septieme heure."
    )


def test_the_recipe_silences_reporting_explicitly_rather_than_by_default():
    """Ne PAS se contenter de retirer `report_to`. Sur transformers 4.x, un
    `report_to` absent vaut None, que `__post_init__` transforme en `"all"` :
    toute integration installee se rebranche toute seule. Le defaut change en
    v5, mais s'en remettre a un defaut qui vient de changer de sens entre deux
    majeures est exactement ce que l'epinglage strict existe pour eviter."""
    assert _recipe_sft_kwarg("report_to") in ("none", ["none"], []), (
        "la recette ne coupe pas explicitement le reporting : un defaut "
        "`all` rebrancherait toute integration presente dans l'image."
    )


# --- Le mode qui exerce le chemin de sauvegarde, avec des periodes courtes --
#
# Constat du 2026-09-03, apres deux runs : `_push_from_checkpoint`,
# `hub_strategy="checkpoint"` et `hub_always_push=True` -- les trois decisions
# dont depend la survie d'un run de 35 h -- n'ont JAMAIS ete executees. La
# fumee ne pousse rien (`push_to_hub=not SMOKE`, pas de jeton d'ecriture) et
# fait 5 pas ; le run reel est mort a 7 h 18, avant le pas 250. Le mecanisme
# est lu dans la source, jamais vu a l'oeuvre.
#
# Une repetition n'atteint pas les regimes periodiques en durant plus
# longtemps : elle les atteint en RACCOURCISSANT LES PERIODES. D'ou ce mode --
# vraie publication, vraie quarantaine, memes droits, memes hub_*, seules les
# periodes changent.
#
# Les tests ci-dessous EVALUENT les expressions de `SFTConfig(...)` sous chaque
# mode plutot que de lire des chaines : une inversion silencieuse de
# `push_to_hub` rendrait la repetition vide, et c'est exactement ce qu'une
# lecture de source ne verrait pas.


def _recipe_literal(name: str):
    """La valeur d'une affectation litterale de PREMIER NIVEAU de la recette.

    Lue dans son AST, pas soufflee par le test : c'est la recette qui decide
    de sa periode de sauvegarde, et le garde doit mesurer ce qu'elle decide."""
    for node in ast.parse(RECIPE.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and any(
            getattr(target, "id", None) == name for target in node.targets
        ):
            return ast.literal_eval(node.value)
    raise AssertionError(f"{name} introuvable dans {RECIPE.name}")


def _rehearsal_module():
    """Le module frere, importe comme le job l'importe (sys.path[0] = son
    repertoire). Les tests lisent ses VRAIES constantes : leur souffler des
    valeurs reviendrait a mesurer le test au lieu de la recette."""
    import sys

    path = str(REPO_ROOT / "scripts" / "training")
    if path not in sys.path:
        sys.path.insert(0, path)
    import checkpoint_rehearsal

    return checkpoint_rehearsal


REHEARSAL_FLAG = "REHEARSAL"


def _sft_kwarg_under(name: str, **flags):
    """La valeur que `SFTConfig(name=...)` prend sous ces drapeaux.

    On compile et on EVALUE l'expression de la recette (`not SMOKE`,
    `5 if SMOKE else -1`, ...) : c'est la seule facon de constater ce que le
    mode produit vraiment.

    `eval` est ici deliberé et borne : l'entree est un noeud d'AST lu dans un
    fichier DE CE DEPOT (la recette), evalue dans un espace de noms qu'on
    fournit entierement. `ast.literal_eval` ne peut pas convenir -- il refuse
    `not SMOKE` et `5 if SMOKE else -1`, qui sont precisement les expressions
    dont on veut connaitre la BRANCHE. Aucune entree utilisateur n'y entre."""
    tree = ast.parse(RECIPE.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and _callee_name(node.func) == "SFTConfig":
            for keyword in node.keywords:
                if keyword.arg == name:
                    namespace = {
                        "SMOKE": False,
                        REHEARSAL_FLAG: False,
                        "QUARANTINE_REPO": "MissawB/fake-quarantine",
                        "HF_TOKEN": "jeton",
                        "model_init_kwargs": {},
                        "REAL_SAVE_STEPS": _recipe_literal("REAL_SAVE_STEPS"),
                        "REHEARSAL_MAX_STEPS": _rehearsal_module().REHEARSAL_MAX_STEPS,
                        "REHEARSAL_SAVE_STEPS": _rehearsal_module().REHEARSAL_SAVE_STEPS,
                    }
                    namespace.update(flags)
                    return eval(  # noqa: S307 -- expression de la recette
                        compile(ast.Expression(keyword.value), "<sft>", "eval"),
                        namespace,
                    )
            raise AssertionError("SFTConfig(...) ne passe pas " + repr(name))
    raise AssertionError("aucun appel a SFTConfig(...) dans " + RECIPE.name)


def test_smoke_never_publishes_and_the_rehearsal_always_does():
    """Le garde qui manquait. Une inversion silencieuse de ces deux-la rend la
    repetition VIDE -- elle tournerait, elle passerait, et le chemin de
    publication resterait aussi peu exerce qu'avant."""
    assert _sft_kwarg_under("push_to_hub", SMOKE=True) is False, (
        "la fumee publierait : elle tourne sans jeton d'ecriture et ses cinq "
        "pas n'ont rien a faire dans la quarantaine."
    )
    rehearsal = {REHEARSAL_FLAG: True}
    assert _sft_kwarg_under("push_to_hub", **rehearsal) is True, (
        "la repetition de checkpoint NE PUBLIE PAS : elle n'exerce donc "
        "aucun des trois mecanismes qu'elle existe pour exercer."
    )
    assert _sft_kwarg_under("push_to_hub") is True, "le run reel ne publie plus"


def test_the_rehearsal_changes_only_the_periods_never_the_mechanism():
    """Un mode qui pousserait ailleurs, ou autrement, ne prouverait rien de ce
    qu'on cherche a prouver. Les trois arguments qui DECIDENT du mecanisme
    doivent etre identiques a ceux du run reel ; seules les periodes bougent."""
    rehearsal = {REHEARSAL_FLAG: True}
    for mechanism in ("hub_strategy", "hub_always_push", "hub_model_id"):
        assert _sft_kwarg_under(mechanism, **rehearsal) == _sft_kwarg_under(
            mechanism
        ), (
            "la repetition change " + repr(mechanism) + " : elle n'exerce plus "
            "le chemin du run reel, donc elle ne prouve rien de lui."
        )

    shortened = {
        name: (_sft_kwarg_under(name), _sft_kwarg_under(name, **rehearsal))
        for name in ("max_steps", "save_steps")
    }
    for name, (real, short) in shortened.items():
        assert short != real, "la repetition ne raccourcit pas " + repr(name)
        assert short >= 1, repr(name) + " ne declenche rien en repetition"
    assert shortened["save_steps"][1] == 1, (
        "la repetition doit sauvegarder a CHAQUE pas : c'est la periode la "
        "plus courte possible, donc la seule qui atteigne le regime en "
        "quelques minutes."
    )
    assert shortened["max_steps"][1] >= 2, (
        "il faut au moins DEUX sauvegardes : une seule ne dirait pas si "
        "`last-checkpoint` est reecrit ou accumule, ni si la poussee "
        "precedente bloque la suivante (hub_always_push=True)."
    )


def test_the_rehearsal_does_not_pay_for_an_evaluation_it_is_not_measuring():
    """L'evaluation est deja repetee par la fumee (au pas 5). La faire tourner
    ici sur le jeu retenu REEL (~788 exemples, ~8 min extrapolees) noierait la
    mesure de la poussee dans une mesure qui n'est pas la sienne. On l'ecarte
    en allongeant SA periode -- pas en coupant le mecanisme."""
    rehearsal = {REHEARSAL_FLAG: True}
    assert _sft_kwarg_under("eval_strategy", **rehearsal) == _sft_kwarg_under(
        "eval_strategy"
    ), "le mecanisme d'evaluation a ete coupe au lieu d'etre deperiodise"
    assert _sft_kwarg_under("eval_steps", **rehearsal) > _sft_kwarg_under(
        "max_steps", **rehearsal
    ), (
        "l'evaluation se declencherait pendant la repetition et son cout "
        "s'ajouterait a celui de la poussee, qu'on mesure."
    )


def test_the_rehearsal_module_carries_the_throughput_the_manifest_measured():
    """La repetition tourne dans le job, qui ne voit que `scripts/training/`.
    Elle porte donc une COPIE du debit mesure, et c'est ici -- seulement ici --
    que la copie rencontre la mesure."""
    import sys

    sys.path.insert(0, str(REPO_ROOT / "scripts" / "training"))
    import checkpoint_rehearsal

    assert (
        checkpoint_rehearsal.MEASURED_SECONDS_PER_STEP
        == _manifest()["measured_throughput"]["seconds_per_step"]
    ), (
        "la repetition juge la duree d'une poussee contre un debit different "
        "de celui que le manifeste a mesure."
    )
