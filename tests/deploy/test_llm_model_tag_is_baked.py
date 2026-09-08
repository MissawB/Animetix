"""Le service ne peut servir qu'un tag que sa propre image a registré.

Ollama 404 sur un tag inconnu, et ce 404 est invisible : `health_check` sonde
`/api/tags` pour la JOIGNABILITÉ et ne vérifie jamais que `model_name` figure
dans la liste. La prod a tourné comme ça -- révision pinnée sur `qwen3.5:9b`,
image bakant `otaku-qwen:7b`.

Ce fichier lit les DÉFAUTS COMMITÉS via regex, sans importer : un
`LLM_MODEL_NAME` posé par un développeur ne doit pas décider si le garde passe.
Complémentaire de test_llm_image_serves_a_model.py, qui teste la valeur
EFFECTIVE en important la constante. Ne pas fusionner : modes de panne différents.
"""

import pathlib
import re

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
DOCKERFILE = ROOT / "deploy" / "Dockerfile.llm"
DEPLOYMENTS = ROOT / "deploy" / "deployments.yaml"
LOCAL_MODELS = ROOT / "backend" / "core" / "utils" / "local_models.py"

# `OTAKU_MODEL` depuis le 2026-09-08 : l'image bake le fine-tune A COTE de la
# base, pour que servir l'un ou l'autre soit une bascule de `LLM_MODEL_NAME` et
# non une reconstruction de ~90 min. Sans lui ici, pinner le fine-tune dans
# deployments.yaml serait refuse alors que l'image le registre bel et bien.
BAKED_ARGS = ("OLLAMA_MODEL", "GUARDRAIL_MODEL", "OTAKU_MODEL")


def _baked_tags() -> set[str]:
    text = DOCKERFILE.read_text(encoding="utf-8")
    tags = set()
    for arg in BAKED_ARGS:
        match = re.search(rf"^ARG {arg}=(?P<tag>\S+)", text, re.MULTILINE)
        assert match, f"ARG {arg} a disparu de Dockerfile.llm"
        tags.add(match.group("tag"))
    return tags


def test_llm_manifest_does_not_pin_an_unbaked_tag():
    llm_env = yaml.safe_load(DEPLOYMENTS.read_text(encoding="utf-8"))["gcp_services"][
        "llm"
    ]["env_vars"]
    pinned = llm_env.get("LLM_MODEL_NAME")
    if pinned is None:
        return  # Pas d'override : la constante de rôle décide, couvert ci-dessous.
    assert pinned in _baked_tags(), (
        f"deployments.yaml pinne LLM_MODEL_NAME={pinned!r}, que Dockerfile.llm ne "
        f"registre jamais (bakés : {sorted(_baked_tags())})."
    )


def test_local_models_default_tag_is_baked():
    match = re.search(
        r'LLM_OLLAMA_MODEL = os\.getenv\(\s*"LLM_MODEL_NAME",\s*"(?P<tag>[^"]+)"',
        LOCAL_MODELS.read_text(encoding="utf-8"),
    )
    assert match, "le défaut de LLM_OLLAMA_MODEL ne correspond plus à la forme attendue"
    assert match.group("tag") in _baked_tags()


def test_guardrail_role_default_tag_is_baked():
    match = re.search(
        r'GUARDRAIL_OLLAMA_MODEL = os\.getenv\(\s*"GUARDRAIL_MODEL_NAME",\s*"(?P<tag>[^"]+)"',
        LOCAL_MODELS.read_text(encoding="utf-8"),
    )
    assert match, "GUARDRAIL_OLLAMA_MODEL n'est plus déclaré dans local_models.py"
    assert match.group("tag") in _baked_tags()


# ---------------------------------------------------------------------------
# LE FINE-TUNE EST BAKE A COTE DE LA BASE
#
# `LLM_MODEL_NAME` choisit lequel des deux tags le service sert : un retour
# arriere est donc une bascule de variable, pas une reconstruction de ~90 min.
# C'est toute la raison de servir un ADAPTER plutot qu'un modele fusionne -- et
# ca ne tient que si LES DEUX tags sont dans l'image.
# ---------------------------------------------------------------------------

DOCKERFILE_TEXT = DOCKERFILE.read_text(encoding="utf-8")


def test_every_declared_tag_is_actually_created():
    """UN ARG N'EST PAS UN BAKE.

    `_baked_tags()` lit des `ARG`. Rien, jusqu'ici, ne verifiait qu'un tag
    declare soit reellement passe a `ollama create` ou `ollama pull` : declarer
    `ARG X=mon-tag` suffisait a faire croire au garde que l'image le registre.
    Le manifeste aurait alors pu pinner un tag absent -- exactement la panne que
    ce fichier existe pour empecher (revision pinnee sur `qwen3.5:9b`, image
    bakant `otaku-qwen:7b`).
    """
    for arg in BAKED_ARGS:
        assert f'"${arg}"' in DOCKERFILE_TEXT, (
            f"ARG {arg} est declare mais sa variable n'est jamais utilisee "
            "dans une commande ollama : le tag n'est pas bake."
        )


def test_the_finetune_tag_is_baked_too():
    """Sans lui, servir le fine-tune demanderait un rebuild -- et le retour
    arriere aussi."""
    tags = _baked_tags()
    assert "otaku-qwen3.8:27b" in tags, (
        f"le tag du fine-tune n'est plus bake (bakes : {sorted(tags)}). "
        "Le promouvoir dans deployments.yaml donnerait un 404 Ollama que "
        "`/health` ne voit pas."
    )
    assert 'ollama create "$OTAKU_MODEL"' in DOCKERFILE_TEXT


def test_the_finetune_tag_is_derived_from_the_base_tag():
    """Renommer la base doit renommer le fine-tune. Deux valeurs ecrites a la
    main divergeraient, et l'image bakerait un adaptateur pose sur une base
    qu'elle ne sert plus."""
    import re as _re

    base = _re.search(r"^ARG OLLAMA_MODEL=(\S+)", DOCKERFILE_TEXT, _re.MULTILINE)
    otaku = _re.search(r"^ARG OTAKU_MODEL=(\S+)", DOCKERFILE_TEXT, _re.MULTILINE)
    assert base and otaku
    assert otaku.group(1) == f"otaku-{base.group(1)}", (
        f"{otaku.group(1)!r} n'est pas `otaku-` + {base.group(1)!r} : les deux "
        "tags ont divergé."
    )


def test_the_two_modelfiles_differ_only_by_the_adapter_line():
    """Le cadre est ecrit UNE fois puis concatene des deux cotes. Deux copies
    divergeraient, et la production servirait un encadrement different de celui
    que la barriere a mesure."""
    assert DOCKERFILE_TEXT.count('TEMPLATE """') == 1, (
        "le cadre ChatML est ecrit plus d'une fois dans Dockerfile.llm : les "
        "deux tags peuvent diverger sans qu'on le voie."
    )
    assert (
        DOCKERFILE_TEXT.count("cat /tmp/Modelfile.frame") == 2
    ), "les deux Modelfiles ne partagent plus le meme cadre"


def test_the_base_tag_is_verified_to_carry_no_adapter():
    """Un tag de base qui porterait un adaptateur ferait servir le fine-tune
    sous le nom de la base : la bascule de `LLM_MODEL_NAME` ne reviendrait alors
    nulle part."""
    assert "! grep -q 'ADAPTER' /tmp/Modelfile.effective" in DOCKERFILE_TEXT


def test_the_finetune_modelfile_is_re_read_for_its_adapter():
    """`ollama create` sort en 0 sur un Modelfile dont le quoting a avale la
    ligne ADAPTER ; le tag existe alors et sert la base nue."""
    assert "grep -q 'ADAPTER' /tmp/Modelfile.otaku.effective" in DOCKERFILE_TEXT


def test_no_credential_is_baked_into_the_image():
    """L'INVARIANT NE DEPEND PAS DE LA VISIBILITE DU DEPOT.

    Le depot de l'adaptateur a d'abord ete prive, et le build montait le jeton
    en secret BuildKit. Il est PUBLIC depuis le 2026-09-08 : le secret a ete
    retire, parce qu'un `--mount=type=secret` rend le `cat /run/secrets/...`
    obligatoire -- tout build lance sans le fournir aurait echoue, sur un depot
    qui n'en demande plus.

    Ce qui reste vrai dans les deux cas, et que ce test garde : un jeton passe
    en `ARG` ou en `ENV` reste LISIBLE dans les couches de l'image publiee.
    """
    for forbidden in ("ARG HF_TOKEN", "ENV HF_TOKEN", "ARG HUGGINGFACE"):
        assert forbidden not in DOCKERFILE_TEXT, (
            f"`{forbidden}` : un jeton passe ainsi reste lisible dans les "
            "couches de l'image. Utiliser un secret BuildKit si le depot "
            "redevient prive."
        )


def test_the_adapter_is_fetched_from_the_promoted_repo():
    """Le GGUF vient du depot CANONIQUE, celui qu'on n'atteint qu'apres un GO
    de la barriere -- jamais de la quarantaine, dont la carte dit en premiere
    ligne que son contenu n'est pas valide."""
    assert "MissawB/otaku-qwen38-27b-adapter" in DOCKERFILE_TEXT
    assert "quarantine" not in DOCKERFILE_TEXT, (
        "l'image tire son adaptateur de la QUARANTAINE : ce depot contient des "
        "artefacts qu'aucune barriere n'a acceptes."
    )


def test_the_pull_retries_because_it_really_fails():
    """MESURE, pas prudence : le premier build reel (2026-09-08) est mort sur
    `max retries exceeded` apres 26 min 37 s, le blob de 16 Go de qwen3.8:27b
    ayant vu son debit tomber de 10 a 4,7 Mo/s. C'est ce qu'un telechargement
    de 17,7 Go fait de temps en temps."""
    assert "_pull()" in DOCKERFILE_TEXT, "le pull ne se reprend plus"
    assert '_pull "$OLLAMA_MODEL"' in DOCKERFILE_TEXT
    assert '_pull "$GUARDRAIL_MODEL"' in DOCKERFILE_TEXT
    assert (
        'ollama pull "$OLLAMA_MODEL" \\' not in DOCKERFILE_TEXT
    ), "un pull direct subsiste a cote de la version qui se reprend"


def test_the_pull_retry_fails_loudly():
    """LE `return 1` EST LOAD-BEARING.

    Une boucle `for` qui s'epuise sort en 0 -- c'est le statut du dernier
    `sleep`. Sans le `return 1`, cinq echecs consecutifs laisseraient la chaine
    `&&` continuer vers un `ollama create` sur un modele ABSENT, et l'image se
    construirait autour d'un tag qui n'existe pas. C'est exactement la panne
    que ce fichier existe pour empecher, deplacee d'un cran.
    """
    body = DOCKERFILE_TEXT[
        DOCKERFILE_TEXT.index("_pull() {") : DOCKERFILE_TEXT.index(
            '_pull "$OLLAMA_MODEL"'
        )
    ]
    assert "return 1" in body, (
        "la fonction de reprise ne signale pas son epuisement : cinq echecs "
        "seraient indiscernables d'un succes."
    )
    assert body.index("return 0") < body.index(
        "return 1"
    ), "le succes doit sortir AVANT la ligne d'echec"
