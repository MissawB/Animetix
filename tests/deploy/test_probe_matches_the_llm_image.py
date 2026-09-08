"""Le probe doit mesurer CE QUE L'IMAGE SERT, pas une approximation.

Le probe existe pour rendre un verdict qui engage 25 h de GPU. Trois façons de
le rendre faux sans qu'aucune commande n'échoue :

- il installe une AUTRE version d'Ollama que `deploy/Dockerfile.llm` (les deux
  valeurs étaient dupliquées à la main, avec pour seul lien un commentaire
  « doit rester egal a Dockerfile.llm ») ;
- il valide un AUTRE tag de base que celui baké ;
- il écrit un Modelfile SANS `TEMPLATE` ni `PARAMETER stop`, alors qu'un
  Modelfile dérivé n'en hérite pas. Sans cadre ChatML, le modèle génère jusqu'au
  bout de sa fenêtre — et le troisième critère du verdict est « produit du texte
  cohérent ». Un adaptateur sain se lirait rouge. Ce dépôt a déjà payé ce piège
  sur le brain (cf. Dockerfile.llm, bloc `TEMPLATE et PARAMETER stop ne sont PAS
  décoratifs`).

Sur le modèle de `test_llm_model_tag_is_baked.py` : on lit les valeurs COMMITÉES
par regex, sans rien exécuter.
"""

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
DOCKERFILE = ROOT / "deploy" / "Dockerfile.llm"
PROBE = ROOT / "scripts" / "training" / "probe_ollama_adapter.sh"
EXPORT = ROOT / "scripts" / "training" / "export_otaku_adapter.sh"
EVALUATOR = ROOT / "scripts" / "training" / "evaluate_otaku_adapter.py"

DOCKERFILE_TEXT = DOCKERFILE.read_text(encoding="utf-8")
PROBE_TEXT = PROBE.read_text(encoding="utf-8")
EXPORT_TEXT = EXPORT.read_text(encoding="utf-8")
EVALUATOR_TEXT = EVALUATOR.read_text(encoding="utf-8")


def _dockerfile_arg(name: str) -> str:
    match = re.search(rf"^ARG {name}=(?P<value>\S+)", DOCKERFILE_TEXT, re.MULTILINE)
    assert match, f"ARG {name} a disparu de deploy/Dockerfile.llm"
    return match.group("value")


def _probe_fallback(name: str, text: str = PROBE_TEXT) -> str:
    """Le repli codé dans le script `text` pour l'ARG `name` du Dockerfile."""
    match = re.search(
        rf"_arg_from_dockerfile\s+{name}\s+(?P<value>[^\s)}}]+)",
        text,
    )
    assert match, (
        f"le script ne dérive plus {name} de Dockerfile.llm : la valeur est "
        f"redevenue un doublon manuel."
    )
    return match.group("value").strip("\"'")


LOCAL_PROBE = ROOT / "scripts" / "training" / "probe_ollama_adapter_local.sh"


def _read_or_fail(path: pathlib.Path) -> str:
    """Lecture différée : contrairement aux constantes `_TEXT` du haut de ce
    fichier, `LOCAL_PROBE` n'existait pas encore quand ces tests ont été
    écrits. Un `read_text` au niveau module aurait fait échouer TOUT le
    fichier à la collecte, y compris les tests sur les scripts déjà commités —
    un signal rouge bruyant plutôt que ciblé."""
    assert path.exists(), f"{path} n'existe pas (encore)"
    return path.read_text(encoding="utf-8")


def test_probe_derives_its_values_from_the_dockerfile():
    """Une valeur recopiée à la main diverge au premier changement, et le probe
    validerait alors une version que l'image ne sert pas."""
    assert "Dockerfile.llm" in PROBE_TEXT
    assert "_arg_from_dockerfile" in PROBE_TEXT


def test_probe_version_fallback_matches_the_dockerfile():
    assert _probe_fallback("OLLAMA_VERSION") == _dockerfile_arg("OLLAMA_VERSION")


def test_probe_base_tag_fallback_matches_the_dockerfile():
    assert _probe_fallback("OLLAMA_MODEL") == _dockerfile_arg("OLLAMA_MODEL")


def test_evaluator_stock_tag_matches_the_dockerfile():
    """`qwen3.8:27b` était écrit en dur dans le probe ET dans l'évaluateur. La
    barrière doit comparer le fine-tune au témoin que l'image sert vraiment."""
    match = re.search(
        r'_dockerfile_arg\(\s*"OLLAMA_MODEL",\s*"(?P<value>[^"]+)"',
        EVALUATOR_TEXT,
    )
    assert match, "l'évaluateur ne dérive plus le tag stock de Dockerfile.llm"
    assert match.group("value") == _dockerfile_arg("OLLAMA_MODEL")


def test_probe_asserts_the_version_it_actually_installed():
    """Imprimer `ollama --version` ne vérifie rien : le verdict porterait sur
    une version que personne n'a lue."""
    assert re.search(r"ollama --version", PROBE_TEXT)
    assert '"$OLLAMA_VERSION"' in PROBE_TEXT
    assert re.search(
        r'INSTALLED_VERSION.*!=?.*OLLAMA_VERSION|\[\s*"\$INSTALLED_VERSION"\s*=\s*"\$OLLAMA_VERSION"\s*\]',
        PROBE_TEXT,
    ), "la version installée n'est comparée à rien"


def test_probe_fails_explicitly_when_ollama_never_answers():
    """La boucle d'attente sortait silencieusement au bout de 60 s ; l'absence
    se manifestait une commande plus loin, avec un message sans rapport."""
    assert "OLLAMA_READY" in PROBE_TEXT
    assert re.search(r'\[\s*"\$OLLAMA_READY"\s*=\s*1\s*\]', PROBE_TEXT)


def test_probe_modelfile_repeats_the_chatml_frame_of_the_image():
    """Un Modelfile dérivé n'hérite ni de `TEMPLATE` ni des `PARAMETER stop`.
    Le probe doit exercer EXACTEMENT le Modelfile que l'export écrira, sinon
    son troisième critère (« produit du texte cohérent ») mesure une absence de
    cadre ChatML plutôt que la qualité de l'adaptateur.

    La façon la plus sûre de ne pas diverger est de ne pas dupliquer : depuis
    la ronde de correction 1, le probe DÉLÈGUE à `register_otaku_tag.sh`. La
    forme du Modelfile est donc vérifiée une seule fois, sur le script qui
    l'écrit — `test_the_registered_modelfile_has_the_shape_the_image_bakes` et
    `test_the_two_sides_differ_only_by_the_adapter_line` ci-dessous. Ce test-ci
    ne garde plus qu'une chose : que la délégation existe."""
    code = _code_only(PROBE_TEXT)
    assert "register_otaku_tag.sh" in code, (
        "le probe n'exerce plus le script qui écrit le Modelfile : sa recette "
        "peut de nouveau diverger de celle de l'export."
    )


def test_probe_runs_the_training_script_with_its_declared_dependencies():
    """Le bloc PEP 723 du script d'entraînement n'est honoré que par `uv run`.
    Lancé par `python` nu sur une machine louée fraîche, il meurt en
    `ModuleNotFoundError: torch` — après le pull de 18 Go."""
    match = re.search(
        r"^\s*[A-Z_=0-9 ]*\buv run\b.*train_otaku_qwen38", PROBE_TEXT, re.MULTILINE
    )
    assert match, "le probe lance l'entraînement sans installer ses dépendances"
    assert not re.search(
        r"^\s*[A-Z_=0-9 ]*python\s+\"?\$\(dirname.*train_otaku_qwen38",
        PROBE_TEXT,
        re.MULTILINE,
    )


def test_the_cheap_unknown_runs_before_the_expensive_training():
    """`convert_lora_to_gguf.py` doit connaître `Qwen3_5ForConditionalGeneration`
    et `git clone --depth 1` prend le master du jour : c'est LE risque neuf. Le
    clone et le téléchargement config-only coûtent deux minutes ; l'entraînement
    de fumée coûte ~54 Go et une heure de GPU. Un échec cher devient gratuit."""
    clone = PROBE_TEXT.index("git clone")
    download = PROBE_TEXT.index("hf download")
    training = PROBE_TEXT.index("train_otaku_qwen38")
    assert clone < training, "llama.cpp est cloné après l'entraînement payé"
    assert download < training, "la config HF est tirée après l'entraînement payé"


def test_both_scripts_clone_llama_cpp_to_the_same_place():
    """Trois conventions (`/tmp/llama.cpp` contre `$WORK/llama.cpp`) pour le
    même outil, dans des scripts qui tournent sur la même machine."""
    texts = [
        (PROBE_TEXT, "probe"),
        (EXPORT_TEXT, "export"),
        (_read_or_fail(LOCAL_PROBE), "probe local"),
    ]
    for text, name in texts:
        assert "/tmp/llama.cpp" not in text, f"{name} garde l'ancienne convention"
        assert '"$WORK/llama.cpp"' in text or "$WORK/llama.cpp" in text


def test_the_download_recipe_is_documented_once():
    """Le même pavé de douze lignes était dupliqué mot pour mot dans les deux
    scripts. Une explication dupliquée est une explication qui divergera."""
    marker = "ne charge jamais les poids"
    local_probe_text = _read_or_fail(LOCAL_PROBE)
    assert EXPORT_TEXT.count(marker) == 1, "la référence canonique a disparu"
    assert PROBE_TEXT.count(marker) == 0, "le pavé est de nouveau dupliqué"
    assert (
        local_probe_text.count(marker) == 0
    ), "le pavé est dupliqué dans le volet local"
    assert "export_otaku_adapter.sh" in PROBE_TEXT, "le renvoi croisé manque"
    assert (
        "export_otaku_adapter.sh" in local_probe_text
    ), "le renvoi croisé manque au volet local"


# ---------------------------------------------------------------------------
# Volet local (scripts/training/probe_ollama_adapter_local.sh) : même question
# de mécanisme, sans louer de carte -- base 0.8B + LoRA public de la même
# architecture. Ces tests gardent les propriétés qui rendent ce volet gratuit
# et non trompeur : il ne pin/installe rien, un écart de version AVERTIT sans
# faire échouer, le Modelfile a la même forme que la production, et les trois
# échecs distincts (conversion / create / charabia) sont nommés explicitement.
# ---------------------------------------------------------------------------


def test_local_probe_derives_its_version_comparison_from_the_dockerfile():
    """Même piège que le probe loué : une valeur recopiée à la main diverge au
    premier changement de deploy/Dockerfile.llm."""
    text = _read_or_fail(LOCAL_PROBE)
    assert "Dockerfile.llm" in text
    assert "_arg_from_dockerfile" in text


def test_local_probe_version_fallback_matches_the_dockerfile():
    text = _read_or_fail(LOCAL_PROBE)
    assert _probe_fallback("OLLAMA_VERSION", text) == _dockerfile_arg("OLLAMA_VERSION")


def test_local_probe_does_not_install_or_pin_ollama():
    """Contrainte du volet local : utiliser l'Ollama déjà présent sur la
    machine, n'en installer ni n'en épingler aucun."""
    text = _read_or_fail(LOCAL_PROBE)
    assert "install.sh" not in text


def test_local_probe_warns_instead_of_failing_on_version_mismatch():
    """Ce volet teste un MÉCANISME, pas une version : contrairement au probe
    loué, un écart de version doit avertir, jamais arrêter le script."""
    text = _read_or_fail(LOCAL_PROBE)
    match = re.search(
        r'if \[ "\$INSTALLED_VERSION" != "\$OLLAMA_VERSION" \]; then'
        r"(?P<body>.*?)\bfi\b",
        text,
        re.DOTALL,
    )
    assert match, "aucune comparaison de version trouvée dans le volet local"
    body = match.group("body")
    assert "AVERTISSEMENT" in body
    assert "exit" not in body, "un écart de version fait échouer le volet local"


def test_local_probe_fails_explicitly_when_ollama_never_answers():
    """Même garde que le probe loué : sans elle, l'absence de serveur ne se
    manifeste qu'une commande plus loin, avec un message sans rapport."""
    text = _read_or_fail(LOCAL_PROBE)
    assert "OLLAMA_READY" in text
    assert re.search(r'\[\s*"\$OLLAMA_READY"\s*=\s*1\s*\]', text)


def test_local_probe_downloads_the_public_adapter_and_config_only_base():
    """Les trois faits établis du probe : la base 0.8B, le LoRA public de la
    même architecture, et la config-only (pas les poids) de sa propre base."""
    text = _read_or_fail(LOCAL_PROBE)
    assert "qwen3.5:0.8b" in text
    assert "nex1ff/Qwen3.5-0.8B-finetuned-LoRA-adapters" in text
    assert "unsloth/Qwen3.5-0.8B" in text
    assert '"config.json"' in text
    assert "tokenizer*" in text


def test_local_probe_modelfile_has_the_same_shape_as_production():
    """Un Modelfile dérivé n'hérite ni de TEMPLATE ni des PARAMETER stop
    (spec §1) : le volet local doit écrire EXACTEMENT ce que la production
    bake, sinon son verdict sur le comportement de génération ne prouve rien
    sur l'image."""
    text = _read_or_fail(LOCAL_PROBE)
    end = text.index('"$WORK/Modelfile"')
    recipe = text[text.rindex("FROM", 0, end) : end]
    assert "ADAPTER" in recipe
    assert "PARAMETER num_ctx" in recipe
    assert 'PARAMETER stop "<|im_start|>"' in recipe
    assert 'PARAMETER stop "<|im_end|>"' in recipe
    assert "TEMPLATE" in recipe
    assert "{{ .System }}" in recipe
    assert "{{ .Prompt }}" in recipe
    assert "{{ .Response }}" in recipe


def test_local_probe_re_reads_what_it_actually_wrote_to_the_modelfile():
    """Comme le probe loué : une erreur de quoting qui avalerait le TEMPLATE
    ne se verrait autrement qu'en génération interminable."""
    text = _read_or_fail(LOCAL_PROBE)
    assert "ollama show probe-local-adapter --modelfile" in text
    assert "grep -q 'TEMPLATE'" in text


def test_local_probe_names_the_three_distinct_failure_modes():
    """Les trois échecs appellent des décisions opposées : la conversion GGUF
    a échoué (llama.cpp ne sait pas), `ollama create` a échoué (Ollama refuse
    l'adaptateur), ou la génération sort du charabia (accepté mais
    inutilisable). Un verdict qui ne les distingue pas ne dit pas quoi faire
    ensuite."""
    text = _read_or_fail(LOCAL_PROBE)
    assert re.search(r"ECHEC 1.*CONVERSION", text)
    assert re.search(r"ECHEC 2.*OLLAMA CREATE", text)
    assert re.search(r"ECHEC 3.*CHARABIA", text, re.IGNORECASE)


def test_local_probe_warns_the_served_base_tag_is_quantized():
    """Sans cette phrase, une génération médiocre se lit comme un échec du
    mécanisme et fait abandonner une approche qui marche : le tag Ollama
    qwen3.5:0.8b est quantifié, l'adaptateur a été entraîné sur les poids
    pleins de sa base."""
    text = _read_or_fail(LOCAL_PROBE)
    verdict = text[text.index("VERDICT ==") :]
    assert re.search(r"quantifi", verdict, re.IGNORECASE)
    assert re.search(r"m[ée]canisme", verdict, re.IGNORECASE)
    assert re.search(r"qualit", verdict, re.IGNORECASE)


# ---------------------------------------------------------------------------
# Réduction du probe loué (scripts/training/probe_ollama_adapter.sh) : il ne
# doit plus payer pour redécouvrir ce que le volet local a déjà tranché
# gratuitement, et doit dire explicitement qu'il ne se lance qu'après.
# ---------------------------------------------------------------------------


def test_probe_only_runs_after_a_positive_local_verdict():
    """Ce que le probe loué coûte n'a de sens qu'une fois le mécanisme acquis
    gratuitement par le volet local."""
    header = PROBE_TEXT[: PROBE_TEXT.index("set -euo pipefail")]
    assert "probe_ollama_adapter_local.sh" in header


def test_probe_no_longer_reproves_what_the_local_probe_already_settled():
    """L'enregistrement de l'architecture qwen3_5 dans llama.cpp est déjà
    prouvé gratuitement par le volet local (fait établi) ; le refaire sur la
    machine louée paierait pour redécouvrir une réponse déjà connue."""
    assert "ALLOW_UNKNOWN_ARCH" not in PROBE_TEXT
    assert 'ARCH="$(python' not in PROBE_TEXT


def test_export_checks_the_adapter_as_a_TRAINED_one():
    """`export_otaku_adapter.sh` ne tourne QUE sur un adaptateur post-
    entrainement. Sans `--trained`, un adaptateur dont tous les `lora_B` sont
    nuls -- rien appris, sortie identique à la base -- n'est qu'un
    avertissement, et la conversion, la publication puis le bake suivent."""
    assert re.search(
        r"check_adapter_sane\.py\"?\s+\"\$ADAPTER_DIR\"\s+--trained", EXPORT_TEXT
    ), (
        "le garde est appelé sans --trained : un adaptateur inerte passe en "
        "avertissement au lieu d'être refusé."
    )


# ---------------------------------------------------------------------------
# Le tag du fine-tune : la barrière l'interrogeait, rien ne le créait.
#
# `evaluate_otaku_adapter.py --finetune` avait pour défaut `otaku-qwen3.8:27b`
# écrit en dur, et AUCUN script du dépôt n'enregistrait ce tag. La barrière
# serait partie en 404 Ollama à l'heure 25, après l'entraînement, la conversion
# et la publication — un 404 que rien en aval ne distingue d'une panne de
# service.
# ---------------------------------------------------------------------------

REGISTER = ROOT / "scripts" / "training" / "register_otaku_tag.sh"


def test_the_finetune_tag_is_derived_from_the_stock_tag_not_retyped():
    """Une seule source. Recopié à la main dans l'évaluateur ET dans le script
    d'enregistrement, le nom du tag divergerait au premier renommage — et la
    barrière interrogerait de nouveau un tag que rien ne crée."""
    assert re.search(
        r'FINETUNE_TAG\s*=\s*f"otaku-\{STOCK_TAG\}"', EVALUATOR_TEXT
    ), "le tag du fine-tune n'est plus dérivé du tag stock lu dans Dockerfile.llm"
    assert re.search(
        r'"--finetune",\s*default=FINETUNE_TAG', EVALUATOR_TEXT
    ), "le défaut de --finetune ne pointe plus sur la source unique"
    assert (
        '"otaku-qwen3.8:27b"' not in EVALUATOR_TEXT
    ), "le tag est de nouveau écrit en dur dans l'évaluateur"


def test_a_script_actually_registers_the_tag_the_gate_asks_for():
    text = _read_or_fail(REGISTER)
    assert "ollama create" in text, "aucun tag n'est créé"
    assert "--print-finetune-tag" in text, (
        "le script d'enregistrement ne demande pas son nom de tag à "
        "l'évaluateur : la valeur est redevenue un doublon."
    )
    assert "otaku-qwen3.8" not in text, "le nom du tag est recopié en dur"


def test_the_registered_modelfile_has_the_shape_the_image_bakes():
    """Un Modelfile dérivé n'hérite ni de `TEMPLATE` ni des `PARAMETER stop`
    (spec §1). Enregistrer le tag sans le cadre ChatML, c'est enregistrer un
    tag qui génère jusqu'au bout de sa fenêtre — et la barrière mesurerait ça
    plutôt que l'adaptateur."""
    code = _code_only(_read_or_fail(REGISTER))
    block = _modelfile_block(code, "FINETUNE_MODELFILE")
    assert "FROM" in block
    assert "ADAPTER" in block
    # Le cadre lui-même vit dans scripts/training/ollama_modelfile.py, partagé
    # avec le point d'entrée du job de barrière. On vérifie donc DEUX choses :
    # que le shell y délègue, et que ce module produit bien le cadre complet.
    frame = re.search(
        r"^_modelfile_frame\(\) \{(?P<body>.*?)^\}", code, re.DOTALL | re.MULTILINE
    )
    assert frame, "le cadre commun n'est plus émis par une fonction"
    # La DÉLÉGATION se vérifie dans le CORPS de la fonction, pas dans le
    # fichier. Trouvé par mutation : remplacer l'appel par un `printf` laissait
    # ce test vert, parce que la ligne qui DÉFINIT `MODELFILE_PY` subsistait
    # plus haut. Un fichier qui mentionne la source unique n'est pas un fichier
    # qui l'interroge.
    body = frame.group("body")
    assert "$MODELFILE_PY" in body and "--frame" in body, (
        "le corps de `_modelfile_frame` n'appelle plus la source unique : le "
        "shell a de nouveau sa propre copie du cadre, qui divergera de celle "
        f"du job de barrière.\nCorps lu :{body}"
    )
    assert (
        "printf" not in body
    ), "le cadre est de nouveau écrit à la main dans ce shell."
    recipe = chr(10).join(_register_frame())
    assert "PARAMETER num_ctx 4096" in recipe
    assert 'PARAMETER stop "<|im_start|>"' in recipe
    assert 'PARAMETER stop "<|im_end|>"' in recipe
    assert "TEMPLATE" in recipe
    assert "{{ .System }}" in recipe
    assert "{{ .Prompt }}" in recipe
    assert "{{ .Response }}" in recipe


def test_the_registration_re_reads_what_ollama_actually_recorded():
    """`ollama create` sort en 0 sur un Modelfile dont le quoting a avalé le
    TEMPLATE. On relit donc l'enregistrement réel, ADAPTER compris : sans lui,
    le tag existe et sert la base nue."""
    text = _read_or_fail(REGISTER)
    assert "--modelfile" in text
    for needle in ("ADAPTER", "num_ctx 4096", "PARAMETER stop", "TEMPLATE", "im_end"):
        assert re.search(
            rf"grep -q '[^']*{re.escape(needle)}", text
        ), f"l'enregistrement effectif n'est pas vérifié sur {needle}"


def test_the_export_chain_registers_the_tag():
    """Sinon l'étape existe et personne ne la lance : c'est exactement l'état
    d'avant, avec un fichier de plus."""
    assert "register_otaku_tag.sh" in EXPORT_TEXT


def test_the_registration_checks_the_gguf_exists_before_calling_ollama():
    """`ollama create` sur un ADAPTER absent échoue avec un message qui parle
    de chemin, pas d'adaptateur."""
    text = _read_or_fail(REGISTER)
    assert re.search(r"\[ -f \"\$GGUF\" \]|-f \"\$GGUF\"", text)


# ---------------------------------------------------------------------------
# Ronde de correction 1 (2026-08-27).
#
# Les gardes ci-dessus lisent du TEXTE, commentaires compris. Deux d'entre eux
# restaient verts sur la panne qu'ils nomment : un commentaire qui mentionne
# `register_otaku_tag.sh` suffisait a « prouver » que l'export l'appelle, et
# remplacer `ollama create` par `true` ne faisait rougir personne. Tout ce qui
# suit lit le CODE, jamais les commentaires.
# ---------------------------------------------------------------------------


def _code_only(text: str) -> str:
    """Le script sans ses lignes de commentaire.

    Un shell très commenté rend `assert "x" in text` sans valeur : la phrase
    qui explique pourquoi on fait `x` suffit à faire passer le test qui vérifie
    qu'on fait `x`."""
    return "\n".join(
        line for line in text.splitlines() if not line.lstrip().startswith("#")
    )


def _shell_statements(block: str) -> list[str]:
    """Les instructions d'un bloc shell, quelle que soit sa mise en forme.

    `{ a; b; } > f` et le même bloc reflowé sur trois lignes sont le même
    shell : on découpe sur `;` ET sur les retours à la ligne, pour qu'un
    reflow au comportement identique ne fasse rougir personne."""
    return [part.strip() for part in re.split(r"[;\n]", block) if part.strip()]


def _modelfile_block(code: str, variable: str) -> str:
    """Le bloc `{ ... } > "$VARIABLE"` qui écrit un Modelfile.

    Une regex `\\{.*?\\} > "\\$VAR"` ne marche pas ici, deux fois : elle part du
    premier `{` du fichier (une expansion `${VAR:-defaut}`), et pour le second
    bloc elle repart de l'accolade du PREMIER — « le bloc » avale alors tout ce
    qui sépare les deux. On remonte donc à l'accolade ouvrante la plus proche.
    """
    lines = code.splitlines()
    # Regex plutot que sous-chaine : `} > "$X"`, `} >"$X"` et `}   > "$X"` sont
    # le meme shell. Un test qui exige une seule de ces formes rougit sur un
    # reflow au comportement identique.
    closing = re.compile(r"\}\s*>\s*\"\$" + re.escape(variable) + r"\"")
    end = next((i for i, line in enumerate(lines) if closing.search(line)), None)
    assert end is not None, f"aucun bloc n'écrit ${variable}"
    start = next(
        (i for i in range(end, -1, -1) if lines[i].lstrip().startswith("{")), None
    )
    assert start is not None, f"bloc ${variable} sans accolade ouvrante"
    body = "\n".join(lines[start : end + 1])
    return body[body.index("{") + 1 : body.rindex("}")]


# --- CRITICAL 1 : le témoin doit être encadré comme le fine-tune -----------


def test_the_stock_witness_is_registered_from_the_same_recipe():
    """Sur la machine louée, le tag stock restait le `ollama pull` brut, avec
    le gabarit du registre — alors que le fine-tune recevait un `TEMPLATE`
    ChatML, des `stop` et `num_ctx 4096`, et qu'en production
    `deploy/Dockerfile.llm` recrée AUSSI le stock avec ce Modelfile capé.

    Deux dégâts : toute différence systématique de gabarit rend
    `count_divergences` ≥ 1 automatiquement, ce qui désamorce la branche
    « Ollama ignore l'ADAPTER » du NO-GO ; et les comptes de corruption
    comparent deux modèles encadrés différemment, ce qui biaise la marge."""
    code = _code_only(_read_or_fail(REGISTER))

    assert re.search(r'ollama create "\$BASE_TAG"', code), (
        "le tag stock n'est pas recréé sur la machine louée : le témoin de la "
        "barrière n'est pas celui que l'image sert."
    )
    assert re.search(r'ollama create "\$FINETUNE_TAG"', code)

    stock = _modelfile_block(code, "STOCK_MODELFILE")
    finetune = _modelfile_block(code, "FINETUNE_MODELFILE")
    assert "ADAPTER" not in stock, "le témoin porte l'adaptateur : il ne témoigne plus"
    assert "ADAPTER" in finetune


def test_the_two_sides_differ_only_by_the_adapter_line():
    """Le cadre ChatML est émis par UN seul endroit, appelé des deux côtés.
    Deux recettes recopiées divergeraient, et la comparaison mesurerait cette
    divergence-là plutôt que l'adaptateur."""
    code = _code_only(_read_or_fail(REGISTER))

    # Le cadre n'est plus écrit dans ce shell du tout : il est demandé à
    # scripts/training/ollama_modelfile.py. Zéro copie ici, une seule là-bas.
    assert code.count('TEMPLATE """') == 0, (
        "le cadre ChatML est de nouveau écrit dans ce script : il existerait "
        "en deux exemplaires avec celui du job de barrière, et les deux côtés "
        "de la comparaison pourraient diverger sans qu'on le voie."
    )
    frame = re.search(r"^_modelfile_frame\(\)", code, re.MULTILINE)
    assert frame, "aucune fonction ne factorise le cadre commun"

    stock = _modelfile_block(code, "STOCK_MODELFILE")
    finetune = _modelfile_block(code, "FINETUNE_MODELFILE")
    for block, name in ((stock, "stock"), (finetune, "fine-tune")):
        assert (
            "_modelfile_frame" in block
        ), f"le bloc {name} n'utilise pas le cadre commun"

    # Le fine-tune, c'est le stock PLUS une instruction. Retirée, les deux
    # blocs doivent redevenir identiques — comparés comme des LISTES
    # D'INSTRUCTIONS, pas comme du texte.
    stock_statements = _shell_statements(stock)
    finetune_statements = [
        statement
        for statement in _shell_statements(finetune)
        if not statement.startswith("printf 'ADAPTER")
    ]
    assert finetune_statements == stock_statements, (
        "les deux Modelfiles diffèrent par autre chose que la ligne ADAPTER :\n"
        f"stock     = {stock_statements}\n"
        f"fine-tune = {finetune_statements}"
    )


def test_the_witness_is_re_read_and_proved_free_of_any_adapter():
    """`ollama create` sort en 0 même si le Modelfile a été mal interprété. Un
    témoin qui porterait un ADAPTER ne se verrait qu'en « zéro divergence »."""
    code = _code_only(_read_or_fail(REGISTER))
    assert re.search(r'ollama show "\$BASE_TAG" --modelfile', code)
    guard = re.search(
        r"if grep -q 'ADAPTER' \"\$STOCK_EFFECTIVE\"; then(?P<body>.*?)\nfi",
        code,
        re.DOTALL,
    )
    assert guard, (
        "l'enregistrement effectif du témoin n'est pas vérifié SANS ADAPTER : "
        "un témoin adapté rendrait « zéro divergence » sur deux modèles "
        "pourtant tous deux adaptés."
    )
    assert "exit 1" in guard.group(
        "body"
    ), "un témoin porteur d'ADAPTER n'arrête pas le script"


def test_the_witness_is_registered_before_the_finetune():
    """Le fine-tune dérive (`FROM`) du tag stock : le recréer après laisserait
    le fine-tune bâti sur la version non capée."""
    code = _code_only(_read_or_fail(REGISTER))
    assert code.index('ollama create "$BASE_TAG"') < code.index(
        'ollama create "$FINETUNE_TAG"'
    )


# --- CRITICAL 2 : rien ne se publie avant le verdict -----------------------


def test_the_export_actually_invokes_the_registration_script():
    """`"register_otaku_tag.sh" in EXPORT_TEXT` restait vrai si l'appel était
    remplacé par un commentaire qui le mentionne. On lit le code."""
    code = _code_only(EXPORT_TEXT)
    assert re.search(
        r"^\s*[A-Z_=\"$/{}. -]*\bbash\b[^\n]*register_otaku_tag\.sh", code, re.MULTILINE
    ), "l'export ne lance pas le script d'enregistrement (seul un commentaire le cite)"


def test_the_export_publishes_only_after_a_GO():
    """`export_otaku_adapter.sh` enchaînait enregistrement puis `hf upload`,
    sans rien entre les deux — et personne, nulle part dans le dépôt, ne
    lançait la barrière. Le GGUF partait sur le Hub sans que le seul contrôle
    qui mesure le COMPORTEMENT ait tourné. Même famille que la publication qui
    précédait le garde NaN, un cran plus bas."""
    code = _code_only(EXPORT_TEXT)
    assert "evaluate_otaku_adapter.py" in code, (
        "l'export ne lance pas la barrière : la publication ne dépend d'aucun "
        "verdict."
    )
    gate = code.index("evaluate_otaku_adapter.py")
    upload = code.index("hf upload")
    register = code.index("register_otaku_tag.sh")
    assert register < gate < upload, (
        "l'ordre prescrit par la spec est enregistrement -> verdict GO -> "
        f"publication ; ordre réel : register={register} gate={gate} "
        f"upload={upload}."
    )


def test_a_no_go_stops_the_export_instead_of_publishing_anyway():
    """Un code de retour ignoré, c'est une barrière décorative."""
    code = _code_only(EXPORT_TEXT)
    gate_block = code[
        code.index("evaluate_otaku_adapter.py") - 400 : code.index("hf upload")
    ]
    assert re.search(r"if\s*!\s*python[^\n]*evaluate_otaku_adapter", gate_block) or (
        "set -e" in code and "|| exit" in gate_block
    ), "le code de sortie de la barrière n'arrête pas la publication"
    assert "exit 1" in gate_block


def test_the_export_does_not_offer_a_way_to_skip_the_gate():
    """Une variable d'échappement finit toujours par être posée « juste cette
    fois », à 25 h de GPU et deux heures du matin."""
    code = _code_only(EXPORT_TEXT)
    assert not re.search(r"SKIP_GATE|NO_GATE|FORCE_UPLOAD", code)


# --- IMPORTANT 5 : l'étape neuve doit être répétée AVANT l'heure 25 --------


def test_the_probe_rehearses_the_registration_script_itself():
    """Le probe réécrivait la recette Modelfile en ligne. Le maillon qui
    manquait — `register_otaku_tag.sh` — se serait donc exécuté pour la
    PREMIÈRE fois après le run payé, alors que le probe existe précisément
    pour payer les inconnues d'avance.

    Deux mutations le montraient mou : remplacer son `ollama create` par
    `true` restait vert (vérifié : 393 passed), et rien n'obligeait la recette
    en ligne à rester celle du script d'enregistrement."""
    code = _code_only(PROBE_TEXT)
    assert re.search(
        r"^\s*[A-Z_=\"$/{}. -]*\bbash\b[^\n]*register_otaku_tag\.sh", code, re.MULTILINE
    ), "le probe n'appelle pas le script d'enregistrement : l'étape neuve n'est jamais répétée"
    assert re.search(
        r"toy-adapter\.gguf", code
    ), "le probe ne lui passe pas le GGUF jouet"


def test_the_probe_no_longer_keeps_a_second_copy_of_the_recipe():
    """Une recette dupliquée est une recette qui divergera — et le probe
    validerait alors un Modelfile que l'export n'écrit plus."""
    code = _code_only(PROBE_TEXT)
    assert "printf 'ADAPTER" not in code, "le probe garde sa propre copie de la recette"
    assert 'TEMPLATE """' not in code
    assert not re.search(
        r"^\s*ollama create", code, re.MULTILINE
    ), "le probe crée encore un tag lui-même au lieu de déléguer"


# ---------------------------------------------------------------------------
# Ronde 2 (2026-08-27) : la répétition doit répéter les PRÉREQUIS.
#
# `register_otaku_tag.sh` faisait `ollama create` sans jamais
# `ollama pull "$BASE_TAG"`, et `export_otaku_adapter.sh` n'installe rien, ne
# sert rien, ne tire rien. `deploy/Dockerfile.llm` fait pull PUIS create : le
# motif prouvé en production n'était reproduit qu'à moitié. Le probe passait
# seulement parce que LUI pull et sert avant de déléguer — le maillon neuf
# était donc répété dans un environnement que la vraie chaîne ne construit
# jamais. Ça échoue fermé, mais à l'heure 25.
# ---------------------------------------------------------------------------


def test_the_dockerfile_still_pulls_before_it_creates():
    """Le motif de référence. S'il change dans l'image, le test suivant
    n'épingle plus rien de réel.

    Depuis le 2026-09-08 le pull passe par `_pull`, une fonction qui REPREND :
    le premier build réel est mort sur `max retries exceeded` après 26 min 37 s
    de téléchargement du blob de 16 Go. Ce test épingle l'ORDRE, pas la forme
    de l'appel — c'est l'ordre qui porte le sens, et `ollama create` sur une
    base absente échoue après tout le reste."""
    pull = DOCKERFILE_TEXT.index('_pull "$OLLAMA_MODEL"')
    create = DOCKERFILE_TEXT.index('ollama create "$OLLAMA_MODEL"')
    assert pull < create


def test_the_registration_pulls_the_base_before_creating_anything():
    """Sans `pull`, `ollama create` échoue sur une base absente — après
    l'entraînement, la conversion GGUF et 25 h payées."""
    code = _code_only(_read_or_fail(REGISTER))
    assert re.search(r'ollama pull "\$BASE_TAG"', code), (
        "le script ne tire pas la base : il ne reproduit qu'à moitié le motif "
        "pull-puis-create prouvé par deploy/Dockerfile.llm."
    )
    assert code.index('ollama pull "$BASE_TAG"') < code.index(
        'ollama create "$BASE_TAG"'
    )


def test_the_registration_says_so_when_ollama_is_not_even_reachable():
    """`ollama create` sur un démon absent sort un message qui parle de
    connexion refusée sur 11434 — sans rapport visible avec l'adaptateur, et lu
    à l'heure 25."""
    code = _code_only(_read_or_fail(REGISTER))
    assert "11434" in code, "la joignabilité d'Ollama n'est jamais vérifiée"
    guard = code[code.index("11434") - 300 : code.index("11434") + 600]
    assert "exit 1" in guard


# ---------------------------------------------------------------------------
# Ronde 2 : le cadre du Modelfile était épinglé contre des LITTÉRAUX.
#
# Les tags et la version d'Ollama sont dérivés de `deploy/Dockerfile.llm`, mais
# le contenu de `_modelfile_frame` était comparé à des chaînes écrites en dur
# dans ce fichier de test. Changer `num_ctx` ou le `TEMPLATE` dans le
# Dockerfile désynchronisait le témoin EN SILENCE — c'est exactement le bug du
# CRITICAL 1, un étage au-dessus : deux modèles encadrés différemment.
#
# On ne dérive pas le cadre dans le shell : il faudrait parser un `RUN`
# multi-ligne à continuations depuis bash, sur la machine louée, ce qui
# ajouterait un maillon non prouvé au moment le plus cher. On le compare donc
# ici, où l'échec est gratuit et immédiat.
# ---------------------------------------------------------------------------


def _printf_directives(block: str) -> list[str]:
    """Les lignes de Modelfile qu'un bloc shell de `printf` produit.

    On interprète les formats simple-quotés comme le ferait `printf` (seul
    l'échappement `\\n` est utilisé ici), puis on retire `FROM` et `ADAPTER` :
    ce sont les deux seules lignes qui ont le droit de différer entre l'image,
    le témoin et le fine-tune."""
    formats = re.findall(r"printf '([^']*)'", block)
    rendered = "".join(fmt.replace("\\n", "\n") for fmt in formats)
    return [
        line
        for line in rendered.split("\n")
        if line.strip() and not line.startswith(("FROM", "ADAPTER"))
    ]


def _dockerfile_frame() -> list[str]:
    """Le cadre que l'image ÉMET, lu là où elle ne l'écrit qu'une fois.

    Depuis le 2026-09-08, `Dockerfile.llm` bake DEUX tags — la base et le
    fine-tune (base + ADAPTER) — pour que le retour arrière soit une bascule de
    `LLM_MODEL_NAME` et non une reconstruction de 90 min. Le cadre est donc
    écrit une seule fois dans `/tmp/Modelfile.frame`, puis concaténé des deux
    côtés : deux copies auraient divergé, et la production servirait alors un
    encadrement différent de celui que la barrière a mesuré."""
    start = DOCKERFILE_TEXT.index("{ printf 'PARAMETER num_ctx")
    end = DOCKERFILE_TEXT.index("} > /tmp/Modelfile.frame")
    return _printf_directives(DOCKERFILE_TEXT[start:end])


MODELFILE_MODULE = ROOT / "scripts" / "training" / "ollama_modelfile.py"


def _frame_lines(text: str) -> list[str]:
    """Les lignes utiles d'un cadre rendu : ni `FROM`, ni `ADAPTER`, ni vide.

    Même filtre que `_printf_directives`, pour que les deux côtés de la
    comparaison soient réduits de la même façon."""
    return [
        line
        for line in text.splitlines()
        if line.strip() and not line.startswith(("FROM", "ADAPTER"))
    ]


def _register_frame() -> list[str]:
    """Le cadre RÉELLEMENT ÉMIS par la source unique, pas une lecture de code.

    Depuis le 2026-09-08 le cadre vit dans `scripts/training/ollama_modelfile.py`
    et non plus dans une fonction shell : la barrière tourne aussi dans un job
    GPU dont le point d'entrée est en Python (ce poste n'a que 8 Go de VRAM
    pour un modèle de 17,7 Go), et deux copies auraient divergé en silence.

    On l'EXÉCUTE au lieu de le lire. Une lecture de source vérifie qu'on a
    écrit quelque chose ; l'exécuter vérifie ce que les deux consommateurs
    reçoivent vraiment."""
    namespace: dict = {}
    exec(
        compile(
            MODELFILE_MODULE.read_text(encoding="utf-8"),  # noqa: S102
            str(MODELFILE_MODULE),
            "exec",
        ),
        namespace,
    )
    return _frame_lines(namespace["frame"]())


def test_the_registration_frame_is_the_one_the_image_bakes():
    """Le témoin et le fine-tune doivent porter EXACTEMENT le cadre de
    l'image. Comparé à des littéraux, ce cadre pouvait dériver du Dockerfile
    sans qu'aucun test ne bouge."""
    baked = _dockerfile_frame()
    registered = _register_frame()

    assert baked, "le bloc Modelfile de deploy/Dockerfile.llm est introuvable"
    assert registered == baked, (
        "le cadre enregistré sur la machine louée n'est plus celui que l'image "
        "bake : le témoin de la barrière et le service de production "
        "n'encadrent plus le modèle de la même façon.\n"
        f"image    = {baked}\n"
        f"register = {registered}"
    )


def test_the_frame_comparison_actually_sees_num_ctx():
    """Anti-vacuité : si l'extraction rendait deux listes vides, le test
    ci-dessus passerait sur du néant."""
    baked = _dockerfile_frame()
    assert any("num_ctx" in line for line in baked)
    assert any("PARAMETER stop" in line for line in baked)
    assert any(line.startswith("TEMPLATE") for line in baked)
