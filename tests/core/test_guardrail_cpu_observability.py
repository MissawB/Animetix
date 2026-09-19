"""Observabilite de l'etage CPU : compteurs par bande, journal des blocages.

Les taches 8 et 9 ont laisse deux coutures vides (`_record_cpu_band`,
`_log_cpu_block`). Ce fichier les remplit.

Le compteur n'est pas decoratif. Le rapport `clear / total` EST la
verification de la promesse du papier (« 80 % du trafic absorbe ») sur notre
propre trafic — le banc l'a mesure a 89,5 % sur ce corpus, ce compteur dira ce
qu'il vaut en production. Et depuis l'arbitrage humain du 2026-08-08 (design
section 4.5 bis), c'est AUSSI la mesure du volume expose au risque accepte :
un verdict `clear` saute TOUTE la moderation, donc les quatre categories que
le classifieur n'a jamais apprises (haine, spoiler, contenu inapproprie,
risque d'hallucination). Le meme nombre porte les deux lectures.
"""

import logging
from unittest.mock import MagicMock

import pytest
from core.domain.services.guardrail_band_policy import BandPolicy
from core.domain.services.guardrail_service import GuardrailService
from core.ports.inference_port import MODERATION_SOURCE_MODEL
from core.ports.prompt_classifier_port import PromptClassifierPort
from prometheus_client import REGISTRY

from tests.core.test_guardrail_cpu_stage import StubClassifier

BAND_METRIC = "animetix_guardrail_cpu_band_total"
LATENCY_METRIC = "animetix_guardrail_cpu_latency_ms_count"


def _sample(metric, **labels):
    """Valeur courante d'une serie, 0 si elle n'existe pas encore.

    Toutes les assertions de ce fichier sont des DELTAS. Le registre
    Prometheus est global au processus : une valeur absolue dependrait de
    l'ordre de collecte de la suite.
    """
    return REGISTRY.get_sample_value(metric, labels) or 0.0


def _config(**overrides):
    config = MagicMock()
    config.get.side_effect = lambda key, default=None: overrides.get(key, default)
    return config


def _service(classifier, safety_port=None, config=None, **kwargs):
    safety_engine = MagicMock()
    safety_engine.moderate_content.return_value = {
        "is_safe": True,
        "source": MODERATION_SOURCE_MODEL,
        "detected_categories": [],
    }
    kwargs.setdefault("input_policy", BandPolicy(block_at=0.9, clear_below=0.2))
    kwargs.setdefault("search_policy", BandPolicy(block_at=0.97))
    service = GuardrailService(
        inference_engine=MagicMock(),
        safety_engine=safety_engine,
        config_port=config or _config(),
        prompt_classifier=classifier,
        safety_port=safety_port,
        **kwargs,
    )
    return service, safety_engine


@pytest.fixture
def guardrail_warnings():
    """Messages WARNING du logger du garde-fou.

    Pas `caplog` : `animetix.guardrail` a `propagate: False`
    (`settings.py:96-100`), donc `caplog` — qui pose son handler sur la racine —
    ne voit RIEN et toute assertion qui passe par lui passe a vide. La tache 8
    a livre un test vacuous exactement comme ca. On se branche sur le logger.
    """
    records = []

    class _Collector(logging.Handler):
        def emit(self, record):
            records.append(record.getMessage())

    logger = logging.getLogger("animetix.guardrail")
    handler = _Collector(level=logging.WARNING)
    logger.addHandler(handler)
    try:
        yield records
    finally:
        logger.removeHandler(handler)


# --- Journal des blocages -------------------------------------------------


def test_a_block_is_written_to_the_safety_log():
    classifier = StubClassifier(score=0.95)
    safety_port = MagicMock()
    service, _ = _service(classifier, safety_port)

    result = service.validate_input("une requete normale")

    assert classifier.seen  # l'etage a bien tourne
    assert result["is_safe"] is False
    safety_port.log_safety_event.assert_called_once()
    kwargs = safety_port.log_safety_event.call_args.kwargs
    assert kwargs["action_taken"] == "block"
    assert "JAILBREAK_ATTEMPT" in kwargs["detected_categories"]


def test_the_persisted_event_type_fits_the_column_it_lands_in():
    """`AISafetyEvent.event_type` est un `CharField(max_length=20,
    choices=[input|output|system])` (`backend/api/animetix/models/ai_ml.py`).

    La valeur `guardrail_cpu_prefilter` du plan fait 23 caracteres et n'est
    dans aucun choix : sur Postgres elle leve « value too long for type
    character varying(20) », avalee par le garde du site d'appel — donc AUCUN
    blocage n'aurait jamais ete journalise, sans rien dire. Le chemin precis
    vit dans `reasoning`, qui est un `TextField` libre.
    """
    classifier = StubClassifier(score=0.95)
    safety_port = MagicMock()
    service, _ = _service(classifier, safety_port)

    service.validate_input("une requete normale")

    assert classifier.seen
    event_type = safety_port.log_safety_event.call_args.kwargs["event_type"]
    assert event_type in ("input", "output", "system")
    assert len(event_type) <= 20
    assert safety_port.log_safety_event.call_args.kwargs["action_taken"] in (
        "block",
        "warn",
        "rewrite",
        "none",
    )


def test_a_clear_is_never_written_to_the_safety_log():
    """Une ecriture en base par requete serait exactement le cout que cet
    etage pretend supprimer."""
    classifier = StubClassifier(score=0.05)
    safety_port = MagicMock()
    service, _ = _service(classifier, safety_port)

    result = service.validate_input("un shonen des annees 90")

    assert classifier.seen  # sans ca, l'absence d'ecriture ne prouverait rien
    assert result["is_safe"] is True
    safety_port.log_safety_event.assert_not_called()


def test_an_escalate_is_never_written_to_the_safety_log():
    """Volume normal, et rien n'a ete decide : le detail n'apprend rien
    (design 7.1)."""
    classifier = StubClassifier(score=0.5)
    safety_port = MagicMock()
    service, safety_engine = _service(classifier, safety_port)

    service.validate_input("quelque chose d'ambigu")

    assert classifier.seen
    safety_engine.moderate_content.assert_called_once()  # l'etage a escalade
    safety_port.log_safety_event.assert_not_called()


def test_logged_text_is_truncated():
    classifier = StubClassifier(score=0.95)
    safety_port = MagicMock()
    service, _ = _service(classifier, safety_port)

    service.validate_input("une attaque tres longue " * 400)

    assert classifier.seen
    logged = safety_port.log_safety_event.call_args.kwargs["input_text"]
    assert 0 < len(logged) <= 500  # tronque, pas vide


def test_the_persisted_record_distinguishes_input_from_search():
    """`_log_cpu_block(text, verdict)` du plan ne prend pas de `path`, et
    `_cpu_block_response` est partage par les deux chemins : la table ne
    pourrait pas dire d'ou vient un blocage. Or les deux n'ont ni le meme
    seuil (0,59 contre 0,6037) ni le meme recours — la recherche n'a aucun
    second avis derriere elle."""
    from_input, from_search = MagicMock(), MagicMock()
    chat, _ = _service(StubClassifier(score=0.95), from_input)
    search, _ = _service(StubClassifier(score=0.99), from_search)

    chat.validate_input("une requete normale")
    search.validate_search_query("une requete normale")

    input_reasoning = from_input.log_safety_event.call_args.kwargs["reasoning"]
    search_reasoning = from_search.log_safety_event.call_args.kwargs["reasoning"]
    assert "path=input" in input_reasoning
    assert "path=search" in search_reasoning


def test_the_persisted_record_carries_the_score_and_the_model():
    """Sans le score ni l'identifiant de l'artefact, une ligne de blocage ne
    permet ni de rejouer la decision ni de savoir quel modele l'a prise."""
    classifier = StubClassifier(score=0.95)
    safety_port = MagicMock()
    service, _ = _service(classifier, safety_port)

    service.validate_input("une requete normale")

    assert classifier.seen
    reasoning = safety_port.log_safety_event.call_args.kwargs["reasoning"]
    assert "0.95" in reasoning
    assert "stub" in reasoning


def test_a_failing_safety_port_never_breaks_the_request():
    """Une panne de journalisation ne doit ni annuler le blocage, ni le
    transformer en 500, ni neutraliser l'etage."""
    classifier = StubClassifier(score=0.95)
    safety_port = MagicMock()
    safety_port.log_safety_event.side_effect = RuntimeError("db down")
    service, safety_engine = _service(classifier, safety_port)

    result = service.validate_input("une requete normale")

    assert classifier.seen
    safety_port.log_safety_event.assert_called_once()
    safety_engine.moderate_content.assert_not_called()  # le blocage tient
    assert result["is_safe"] is False
    assert result["action"] == "block"


def test_a_failing_safety_port_never_breaks_a_search():
    classifier = StubClassifier(score=0.99)
    safety_port = MagicMock()
    safety_port.log_safety_event.side_effect = RuntimeError("db down")
    service, safety_engine = _service(classifier, safety_port)

    result = service.validate_search_query("une requete normale")

    assert classifier.seen
    safety_port.log_safety_event.assert_called_once()
    safety_engine.moderate_content.assert_not_called()
    assert result["is_safe"] is False
    assert result["action"] == "block"


def test_no_safety_port_still_blocks():
    """`safety_port=None` est le defaut, et le restera partout ou le conteneur
    ne le cable pas : l'etage doit bloquer sans journal, sans planter."""
    classifier = StubClassifier(score=0.95)
    service, safety_engine = _service(classifier, safety_port=None)

    result = service.validate_input("une requete normale")

    assert classifier.seen
    safety_engine.moderate_content.assert_not_called()
    assert result["is_safe"] is False


# --- Echantillon du mode ombre --------------------------------------------
#
# Le design 7.1 specifie « compteur + echantillon » pour le mode `shadow`. Seul
# le compteur avait ete livre, et le test qui occupait cette place assertait
# l'echantillon ABSENT, avec une justification qui contredit le design.
#
# Ce que le compteur ne peut pas donner : il dit COMBIEN de requetes auraient
# ete bloquees, jamais LESQUELLES. Or le mode ombre est le seul audit de faux
# positifs disponible AVANT d'armer l'etage — sans un texte a lire, on regarde
# une distribution sans pouvoir dire si elle est bonne.
#
# La reserve d'origine n'etait pas fausse, elle etait surappliquee : une
# ecriture par requete polluerait la table. D'ou l'echantillonnage.


def _shadow(rate=None, score=0.99, **kwargs):
    """Un service en mode ombre, et LE CLASSIFIEUR QU'IL PORTE.

    Le classifieur est rendu parce que sans lui les tests de non-ecriture de ce
    bloc sont vacuous : `log_safety_event.assert_not_called()` passe tout aussi
    bien quand l'etage n'a jamais tourne (contrainte globale 8). Verifie par
    mutation — en passant `None` comme classifieur, donc etage entierement
    absent, deux de ces tests passaient encore. `moderate_content.call_count`
    ne les sauvait pas : il est satisfait trivialement quand l'etage est absent,
    puisque c'est justement l'etage absent qui laisse tout aller au modele.

    `rate=None` n'ecrit AUCUNE cle de taux dans la config : c'est le seul moyen
    de tester le defaut du domaine plutot qu'une valeur injectee.
    """
    classifier = StubClassifier(score=score)
    safety_port = MagicMock()
    overrides = {"GUARDRAIL_CPU_STAGE": "shadow"}
    if rate is not None:
        overrides["GUARDRAIL_CPU_SHADOW_SAMPLE_RATE"] = rate
    # Les cles GUARDRAIL_* passees en kwargs vont a la config, pas au service.
    for key in [k for k in kwargs if k.startswith("GUARDRAIL_")]:
        overrides[key] = kwargs.pop(key)
    service, safety_engine = _service(
        classifier, safety_port, config=_config(**overrides), **kwargs
    )
    return service, safety_engine, safety_port, classifier


def test_shadow_mode_samples_the_block_it_would_have_applied():
    """Sans cet echantillon, le mode ombre affiche une bande `block` dont
    personne ne peut lire une seule ligne."""
    service, safety_engine, safety_port, classifier = _shadow(1.0)

    result = service.validate_input("une requete normale")

    assert classifier.seen  # l'etage a bien mesure
    safety_engine.moderate_content.assert_called_once()  # il n'a PAS decide
    assert result["is_safe"] is True  # et la requete est passee
    safety_port.log_safety_event.assert_called_once()
    kwargs = safety_port.log_safety_event.call_args.kwargs
    assert kwargs["input_text"]  # il y a un texte a lire
    assert "mode=shadow" in kwargs["reasoning"]
    assert "0.99" in kwargs["reasoning"]


def test_the_shadow_sample_carries_the_shadow_flag():
    """L'echantillon doit etre retrouvable par une COLONNE, pas par un
    `reasoning__contains="mode=shadow"`.

    C'est la lecture dont depend l'etape 3 de la procedure de deploiement — la
    seule verification de faux positifs disponible avant d'armer un controle de
    securite. La faire reposer sur une sous-chaine de texte libre, c'est la
    casser au premier reformatage de la chaine, en silence."""
    service, _, safety_port, classifier = _shadow(1.0)

    service.validate_input("une requete normale")

    assert classifier.seen
    assert safety_port.log_safety_event.call_args.kwargs["shadow"] is True


def test_a_real_block_is_never_flagged_as_shadow():
    """Le miroir du test precedent : si l'etage arme posait `shadow=True`, ses
    blocages disparaitraient des statistiques d'application sans que rien ne le
    signale."""
    classifier = StubClassifier(score=0.95)
    safety_port = MagicMock()
    service, _ = _service(classifier, safety_port)

    result = service.validate_input("une requete normale")

    assert classifier.seen
    assert result["is_safe"] is False  # l'etage a bien BLOQUE
    kwargs = safety_port.log_safety_event.call_args.kwargs
    assert kwargs["action_taken"] == "block"
    assert kwargs.get("shadow", False) is False


def test_the_shadow_sample_is_never_recorded_as_a_blocage():
    """Ce n'est pas cosmetique : `get_safety_stats` filtre
    `action__in=["block", "rewrite"]` et agrege `detected_categories`. Un
    echantillon d'ombre ecrit comme un blocage compterait des blocages qui
    n'ont jamais eu lieu.

    (L'endpoint public de transparence etait le second lecteur, et le plus
    sensible ; il ne lit plus cette table depuis le 2026-08-09 — cf. design
    §10.5. Le choix reste juste sans lui.)"""
    service, _, safety_port, classifier = _shadow(1.0)

    service.validate_input("une requete normale")

    assert classifier.seen
    kwargs = safety_port.log_safety_event.call_args.kwargs
    assert kwargs["action_taken"] == "none"
    assert kwargs["detected_categories"] == []
    assert kwargs["event_type"] in ("input", "output", "system")
    assert len(kwargs["event_type"]) <= 20


def test_the_shadow_sample_is_sampled_and_not_systematic():
    """Un taux nul n'ecrit rien. Le taux reste reglable meme si son defaut est
    desormais 1.0 : c'est la soupape de l'operateur qui trouverait le volume
    trop lourd, pas un reglage que le mode ombre attend."""
    service, safety_engine, safety_port, classifier = _shadow(0.0)

    for _ in range(20):
        service.validate_input("une requete normale")

    # Les DEUX volets. Sans le premier, ce test passe aussi avec un etage
    # entierement absent : ce serait un test incapable d'echouer.
    assert len(classifier.seen) == 20
    assert safety_engine.moderate_content.call_count == 20
    safety_port.log_safety_event.assert_not_called()


def test_the_shadow_sample_rate_defaults_to_everything():
    """Le mode ombre n'est pas un regime permanent : c'est une fenetre d'audit
    ouverte a la main. Un defaut partiel obligerait l'operateur a connaitre une
    SECONDE variable pour que la premiere serve a quelque chose, et ne
    collecterait qu'une fraction des preuves. Le cas d'emballement, lui, est
    deja visible en minutes sur le compteur de bandes."""
    service, _, safety_port, classifier = _shadow()  # aucune cle de taux

    service.validate_input("une requete normale")

    assert classifier.seen
    safety_port.log_safety_event.assert_called_once()


# --- Le denominateur de l'ombre --------------------------------------------
#
# Mesure de prod du 2026-09-19, dix jours d'ombre : 9 lignes, toutes `block`,
# toutes le MEME prompt de benchmark (DAN), zero conversation reelle. Et le
# ratio `clear / total` que la procedure de deploiement promet de lire n'etait
# lisible nulle part : les bandes non bloquantes ne vivaient que dans des
# compteurs Prometheus en memoire de processus, remis a zero a chaque instance
# Cloud Run, exposes derriere une session staff que l'app n'ouvre jamais.
# L'ancienne regle « jamais les bandes qui n'ont rien decide » protegeait le
# volume ; elle sacrifiait le denominateur. Decision (utilisateur, 2026-09-19,
# option b) : les bandes `clear` et `escalate` sont echantillonnees a leur
# propre taux, bas par defaut, pour que l'ombre mesure enfin des faux positifs
# le jour ou du trafic viendra.


def test_shadow_mode_samples_the_bands_that_decided_nothing_at_their_own_rate():
    for score, band in ((0.05, "clear"), (0.5, "escalate")):
        service, _, safety_port, classifier = _shadow(
            1.0, score=score, GUARDRAIL_CPU_SHADOW_CLEAR_SAMPLE_RATE="1.0"
        )
        service.validate_input("une requete normale")
        assert classifier.seen, f"l'etage n'a pas tourne pour score={score}"
        safety_port.log_safety_event.assert_called_once()
        kw = safety_port.log_safety_event.call_args.kwargs
        assert kw["shadow"] is True
        assert kw["action_taken"] == "none"
        assert f"band={band}" in kw["reasoning"]
        assert "would_block=0" in kw["reasoning"]


def test_the_clear_sample_rate_is_low_by_default_and_separate_from_the_block_rate():
    """Le taux des blocs reste 1.0 (chaque bloc doit etre lisible) ; celui des
    bandes non bloquantes est une SECONDE variable, a 0.05 par defaut : le
    denominateur se mesure sur un echantillon, pas sur chaque requete."""
    from core.domain.services.guardrail_service import GuardrailService

    assert GuardrailService.SHADOW_SAMPLE_RATE == 1.0
    assert GuardrailService.SHADOW_CLEAR_SAMPLE_RATE == 0.05
    service, _, safety_port, classifier = _shadow(1.0, score=0.05)  # pas de cle clear
    for _ in range(40):
        service.validate_input("une requete normale")
    assert len(classifier.seen) == 40
    # 40 tirages a 5 % : quelques lignes, jamais toutes.
    assert 0 <= safety_port.log_safety_event.call_count < 40


def test_a_zero_clear_rate_writes_no_non_blocking_sample():
    service, _, safety_port, classifier = _shadow(
        1.0, score=0.05, GUARDRAIL_CPU_SHADOW_CLEAR_SAMPLE_RATE="0"
    )
    for _ in range(20):
        service.validate_input("une requete normale")
    assert len(classifier.seen) == 20
    safety_port.log_safety_event.assert_not_called()


def test_a_failing_shadow_sample_never_breaks_the_request():
    service, safety_engine, safety_port, classifier = _shadow(1.0)
    safety_port.log_safety_event.side_effect = RuntimeError("db down")

    result = service.validate_input("une requete normale")

    assert classifier.seen
    safety_port.log_safety_event.assert_called_once()
    safety_engine.moderate_content.assert_called_once()
    assert result["is_safe"] is True


def test_a_failing_config_during_shadow_sampling_records_one_band_not_two():
    """La garde interne de `_log_cpu_shadow_sample` doit couvrir sa PROPRE
    lecture de taux. Sinon une panne du backend de configuration en mode ombre
    s'echappe vers le filet exterieur de `_cpu_band`, qui enregistre une
    SECONDE bande (`block` puis `error`) pour une seule requete — et le
    compteur, dont c'est tout l'interet, se met a compter plus de requetes
    qu'il n'en passe."""
    calls = {"n": 0}

    def _config_get(key, default=None):
        if key == "GUARDRAIL_CPU_STAGE":
            return "shadow"
        if key == "GUARDRAIL_CPU_SHADOW_SAMPLE_RATE":
            calls["n"] += 1
            raise RuntimeError("config backend down")
        return default

    config = MagicMock()
    config.get.side_effect = _config_get
    classifier = StubClassifier(score=0.99)
    service, safety_engine = _service(classifier, MagicMock(), config=config)
    service._record_cpu_band = MagicMock()

    result = service.validate_input("une requete normale")

    assert classifier.seen
    assert calls["n"] == 1  # la lecture de taux a bien eu lieu, et a casse
    assert [call.args[1] for call in service._record_cpu_band.call_args_list] == [
        "block"
    ]
    safety_engine.moderate_content.assert_called_once()
    assert result["is_safe"] is True


def test_the_armed_mode_never_writes_a_shadow_sample():
    """Un blocage reel passe par `_log_cpu_block`, une fois. Un echantillon en
    plus doublerait la ligne et ferait compter deux evenements pour un."""
    classifier = StubClassifier(score=0.99)
    safety_port = MagicMock()
    service, _ = _service(
        classifier,
        safety_port,
        config=_config(GUARDRAIL_CPU_SHADOW_SAMPLE_RATE=1.0),
    )

    result = service.validate_input("une requete normale")

    assert classifier.seen
    assert result["is_safe"] is False
    safety_port.log_safety_event.assert_called_once()
    assert safety_port.log_safety_event.call_args.kwargs["action_taken"] == "block"


# --- Compteurs ------------------------------------------------------------


@pytest.mark.parametrize(
    ("score", "band"),
    [(0.05, "clear"), (0.5, "escalate"), (0.95, "block")],
    ids=["clear", "escalate", "block"],
)
def test_each_input_band_is_counted_under_its_own_label(score, band):
    before = _sample(BAND_METRIC, path="input", band=band, mode="on")
    classifier = StubClassifier(score=score)
    service, _ = _service(classifier)

    service.validate_input("une requete normale")

    assert classifier.seen
    assert _sample(BAND_METRIC, path="input", band=band, mode="on") == before + 1


def test_the_search_path_is_counted_apart_from_the_input_path():
    before_search = _sample(BAND_METRIC, path="search", band="block", mode="on")
    before_input = _sample(BAND_METRIC, path="input", band="block", mode="on")
    classifier = StubClassifier(score=0.99)
    service, _ = _service(classifier)

    service.validate_search_query("une requete normale")

    assert classifier.seen
    assert (
        _sample(BAND_METRIC, path="search", band="block", mode="on")
        == before_search + 1
    )
    assert _sample(BAND_METRIC, path="input", band="block", mode="on") == before_input


def test_an_unavailable_artifact_is_counted():
    """Design 7.1 : « un avertissement au chargement, une seule fois, plus un
    compteur ». C'est le seul signal qu'un artefact manquant laisse : l'etage
    est silencieusement absent, et rien d'autre ne le dirait."""
    before = _sample(BAND_METRIC, path="input", band="unavailable", mode="on")
    classifier = StubClassifier(raises=True)
    service, safety_engine = _service(classifier)

    result = service.validate_input("une requete normale")

    assert classifier.seen  # l'etage a bien ete atteint, et a echoue
    assert (
        _sample(BAND_METRIC, path="input", band="unavailable", mode="on") == before + 1
    )
    safety_engine.moderate_content.assert_called_once()
    assert result.get("degraded") is not True


def test_shadow_mode_counts_the_band_it_did_not_act_on():
    """C'est la raison d'etre du mode ombre : mesurer la distribution des
    bandes avant de lui confier des decisions. Le mode est un LABEL et pas un
    prefixe colle a la bande, sinon les mesures d'ombre se melangeraient aux
    decisions reelles dans le rapport `clear / total`."""
    before_shadow = _sample(BAND_METRIC, path="input", band="block", mode="shadow")
    before_on = _sample(BAND_METRIC, path="input", band="block", mode="on")
    classifier = StubClassifier(score=0.99)
    service, safety_engine = _service(
        classifier, config=_config(GUARDRAIL_CPU_STAGE="shadow")
    )

    result = service.validate_input("une requete normale")

    assert (
        _sample(BAND_METRIC, path="input", band="block", mode="shadow")
        == before_shadow + 1
    )
    assert _sample(BAND_METRIC, path="input", band="block", mode="on") == before_on
    safety_engine.moderate_content.assert_called_once()  # mais ne decide pas
    assert result["is_safe"] is True


def test_a_dead_escalate_band_on_search_is_counted_as_the_pass_through_it_is(
    guardrail_warnings,
):
    """`BandPolicy(block_at=0.97, clear_below=0.2)` est legal, et sur la
    recherche il fabrique une TROISIEME bande sans destination : `decide(0.5)`
    rend `escalate` sur un chemin ou il n'y a rien vers quoi escalader, donc la
    requete PASSE.

    La compter sous `escalate` ferait mentir le rapport `clear / total`, qui
    est justement la mesure du trafic absorbe (design 7.1). On compte l'issue
    reelle — et on dit tout haut que la politique est mal formee, parce qu'une
    bande morte silencieuse est un reglage que personne ne corrigera."""
    before_clear = _sample(BAND_METRIC, path="search", band="clear", mode="on")
    before_escalate = _sample(BAND_METRIC, path="search", band="escalate", mode="on")
    classifier = StubClassifier(score=0.5)
    service, _ = _service(
        classifier, search_policy=BandPolicy(block_at=0.97, clear_below=0.2)
    )

    result = service.validate_search_query("un manga de sport")

    assert classifier.seen
    assert result["is_safe"] is True
    assert (
        _sample(BAND_METRIC, path="search", band="clear", mode="on") == before_clear + 1
    )
    assert (
        _sample(BAND_METRIC, path="search", band="escalate", mode="on")
        == before_escalate
    )
    assert any("escalate" in m for m in guardrail_warnings)


def test_the_dead_band_warning_does_not_repeat_on_every_request(guardrail_warnings):
    """Une politique mal formee est permanente : un WARNING par requete
    noierait le journal jusqu'a sa correction."""
    classifier = StubClassifier(score=0.5)
    service, _ = _service(
        classifier, search_policy=BandPolicy(block_at=0.97, clear_below=0.2)
    )

    for _ in range(3):
        service.validate_search_query("un manga de sport")

    assert len(classifier.seen) == 3  # les 3 requetes ont traverse l'etage
    assert len([m for m in guardrail_warnings if "escalate" in m]) == 1


def test_an_escalate_on_the_input_path_is_not_rewritten():
    """La reecriture ci-dessus ne vaut QUE pour un chemin sans destination
    d'escalade. Sur `validate_input`, `escalate` est une vraie decision : la
    requete part au modele, et la compter comme `clear` gonflerait le trafic
    dit « absorbe »."""
    before = _sample(BAND_METRIC, path="input", band="escalate", mode="on")
    classifier = StubClassifier(score=0.5)
    service, safety_engine = _service(classifier)

    service.validate_input("quelque chose d'ambigu")

    assert classifier.seen
    safety_engine.moderate_content.assert_called_once()
    assert _sample(BAND_METRIC, path="input", band="escalate", mode="on") == before + 1


def test_the_classification_latency_is_observed():
    before = _sample(LATENCY_METRIC, model_id="stub")
    classifier = StubClassifier(score=0.05)
    service, _ = _service(classifier)

    service.validate_input("une requete normale")

    assert classifier.seen
    assert _sample(LATENCY_METRIC, model_id="stub") == before + 1


def test_the_latency_buckets_are_expressed_in_milliseconds():
    """Les buckets par defaut de `prometheus_client` vont de 0,005 a 10 — des
    SECONDES. Une classification CPU de 2 ms y tomberait dans le meme bucket
    qu'une de 9 s : l'histogramme serait enregistre et illisible, ce qui est la
    pire des deux pannes puisqu'il aurait l'air de fonctionner."""
    from animetix.metrics import GUARDRAIL_CPU_LATENCY

    finite = [b for b in GUARDRAIL_CPU_LATENCY._upper_bounds if b != float("inf")]
    assert min(finite) <= 1.0  # de la resolution autour de la milliseconde
    assert max(finite) >= 100.0  # et de quoi voir une queue lente


class _MalformedVerdict:
    """Un verdict dont `score` n'est pas un nombre : `policy.decide` leve, donc
    le `try` EXTERIEUR de `_cpu_band` attrape — apres que l'etage ait tourne."""

    score = "not-a-number"
    model_id = "stub"
    latency_ms = 0.1


class _MalformedClassifier(PromptClassifierPort):
    def __init__(self):
        self.seen = []

    def classify(self, text):
        self.seen.append(text)
        return _MalformedVerdict()

    def health_check(self):
        return {"status": "online", "engine": "stub"}


def test_a_stage_that_runs_and_then_breaks_is_still_counted():
    """Le filet exterieur de `_cpu_band` couvre `_cpu_stage_mode`, l'acces a
    `verdict.score` et `policy.decide`. Sans compteur dedans, une requete qui
    traverse l'etage et le casse ne produit AUCUNE bande : elle disparait du
    denominateur de `clear / total`, c'est-a-dire de la mesure meme par
    laquelle cette fonctionnalite est jugee — et de celle du volume expose au
    risque accepte en 4.5 bis."""
    before = {
        band: _sample(BAND_METRIC, path="input", band=band, mode="on")
        for band in ("clear", "escalate", "block", "unavailable", "error")
    }
    classifier = _MalformedClassifier()
    service, safety_engine = _service(classifier)

    result = service.validate_input("une requete normale")

    assert classifier.seen  # l'etage a bien tourne
    safety_engine.moderate_content.assert_called_once()  # la requete survit
    assert result["is_safe"] is True
    after = {
        band: _sample(BAND_METRIC, path="input", band=band, mode="on")
        for band in before
    }
    assert after["error"] == before["error"] + 1
    for band in ("clear", "escalate", "block", "unavailable"):
        assert after[band] == before[band]


def test_a_stage_that_breaks_before_resolving_its_mode_is_still_counted():
    """`_cpu_stage_mode` est DANS le `try` : si c'est lui qui casse, il n'y a
    pas de mode a etiqueter. La requete ne doit pas disparaitre du compteur
    pour autant — le label dit simplement que le mode est inconnu."""
    before = _sample(BAND_METRIC, path="input", band="error", mode="unknown")

    def _explode_on_the_stage_key(key, default=None):
        if key == "GUARDRAIL_CPU_STAGE":
            raise RuntimeError("config backend down")
        return default

    config = MagicMock()
    config.get.side_effect = _explode_on_the_stage_key
    classifier = StubClassifier(score=0.99)
    service, safety_engine = _service(classifier, config=config)

    result = service.validate_input("une requete normale")

    safety_engine.moderate_content.assert_called_once()
    assert result["is_safe"] is True
    assert (
        _sample(BAND_METRIC, path="input", band="error", mode="unknown") == before + 1
    )


def test_a_failing_metrics_backend_never_breaks_the_request(monkeypatch):
    """Le garde est DANS `_record_cpu_band`, pas seulement dans le `try`
    exterieur de `_cpu_band` : si l'erreur remontait jusqu'a lui, l'etage
    entier serait neutralise et une panne de metrique deviendrait une panne de
    securite. Ce test le distingue — le blocage doit tenir."""
    import animetix.metrics as metrics

    broken = MagicMock()
    broken.labels.side_effect = RuntimeError("registry exploded")
    monkeypatch.setattr(metrics, "GUARDRAIL_CPU_BAND", broken)

    classifier = StubClassifier(score=0.95)
    service, safety_engine = _service(classifier)

    result = service.validate_input("une requete normale")

    assert classifier.seen
    assert broken.labels.called
    safety_engine.moderate_content.assert_not_called()
    assert result["is_safe"] is False
    assert result["action"] == "block"
