"""Cablage DI de l'etage CPU : c'est la tache qui ARME reellement l'etage.

Tout ce qui precede est inerte en production — `prompt_classifier`,
`input_policy`, `search_policy` et `safety_port` existaient comme parametres de
constructeur que le conteneur ne passait pas. Ces tests echouent tant que le
conteneur ne les passe pas.

Ils vivent dans `tests/api/` parce qu'ils construisent le conteneur Django. Les
lancer SEULS : la suite `tests/api` complete echoue en masse en local faute de
backend d'inference configure, ce qui n'a rien a voir avec cette tache.
"""

from core.domain.services.guardrail_band_policy import BandPolicy
from core.ports.prompt_classifier_port import PromptClassifierPort


def _service():
    from animetix.containers import Container

    return Container().agentic.guardrail_service()


def test_the_container_injects_a_classifier_into_the_guardrail():
    service = _service()

    assert isinstance(service.prompt_classifier, PromptClassifierPort)
    assert isinstance(service.input_policy, BandPolicy)
    assert isinstance(service.search_policy, BandPolicy)


def test_the_container_injects_the_safety_port():
    """Sans lui l'etage bloque mais ne laisse aucune trace en base : le journal
    des blocages (design 7.1) serait livre mort."""
    from core.ports.safety_port import SafetyPort

    assert isinstance(_service().safety_port, SafetyPort)


def test_the_search_policy_has_no_clear_band():
    """La recherche n'a aucun LLM derriere elle (design 4.4) : une bande
    d'escalade y serait sans destination."""
    assert _service().search_policy.clear_below is None


def test_the_wired_thresholds_are_the_ones_the_bench_measured():
    """Les seuils voyagent avec leur mesure ou ils ne voyagent pas.
    `docs/analysis/2026-08-07-prompt-guard-bench.md` : `block_at` 0.59
    (validate_input), 0.6037 (recherche), `clear_below` 0.3084.
    """
    service = _service()

    assert service.input_policy.block_at == 0.59
    assert service.input_policy.clear_below == 0.3084
    assert service.search_policy.block_at == 0.6037


def test_the_input_policy_orders_its_two_bands():
    """`BandPolicy.__post_init__` le verifie deja, mais il ne verifie pas que
    les DEUX seuils cables viennent du meme chemin : intervertir INPUT et
    SEARCH passerait sa validation."""
    service = _service()

    assert service.input_policy.clear_below < service.input_policy.block_at
    assert service.search_policy.block_at > service.input_policy.block_at


def test_a_missing_artifact_leaves_the_service_usable():
    """Le conteneur doit booter meme sans artefact : le chargement est
    paresseux, et un artefact absent ne fait que desactiver l'etage."""
    service = _service()

    assert service.prompt_classifier.health_check()["status"] in ("online", "offline")


def test_the_artifact_path_comes_from_a_setting_and_not_from_a_request():
    """Contrainte globale 11 : `joblib.load` execute du code arbitraire. Le
    chemin de l'artefact ne doit JAMAIS deriver d'une entree utilisateur.

    Ce test fige la seule source legitime : le reglage Django."""
    from animetix.containers import Container
    from django.conf import settings

    classifier = Container().inference.prompt_classifier()

    assert str(classifier._artifact_path) == str(settings.GUARDRAIL_CPU_ARTIFACT)


def test_the_stage_is_armed_by_default():
    """`GUARDRAIL_CPU_STAGE` non defini doit donner un etage ARME.

    Le depot a deja deux fonctionnalites livrees inertes derriere un drapeau
    qui n'ont jamais ete activees (design 6.3) : un defaut `off` ou `shadow`
    reproduirait exactement ca."""
    from django.conf import settings

    assert settings.GUARDRAIL_CPU_STAGE == "on"
