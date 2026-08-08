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


def test_shadow_mode_does_not_write_to_the_safety_log():
    """Le mode ombre mesure, il ne bloque pas. Y ecrire un blocage qui n'a pas
    eu lieu polluerait la table qui sert a analyser les vrais."""
    classifier = StubClassifier(score=0.99)
    safety_port = MagicMock()
    service, safety_engine = _service(
        classifier, safety_port, config=_config(GUARDRAIL_CPU_STAGE="shadow")
    )

    result = service.validate_input("une requete normale")

    assert classifier.seen  # l'etage a bien mesure
    safety_engine.moderate_content.assert_called_once()  # mais n'a pas decide
    assert result["is_safe"] is True
    safety_port.log_safety_event.assert_not_called()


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
