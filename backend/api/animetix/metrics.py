from prometheus_client import REGISTRY, Counter, Gauge, Histogram


def _collector(factory, name, documentation, labelnames=(), **kwargs):
    """Idempotent collector factory, any metric type.

    Prometheus registers every metric on a process-global default registry and
    raises ``ValueError: Duplicated timeseries in CollectorRegistry`` if the same
    name is registered twice. That happens whenever this module is imported a
    second time in one process — e.g. a test that ``importlib.reload``s a module
    which transitively imports this one. Returning the already-registered
    collector makes re-import a no-op instead of a crash, so metric-consuming
    tests stop failing based on suite import order.

    Looking the name up as it is written here works for every type: the registry
    indexes a collector under its sample names too, so a ``Counter`` declared as
    ``foo_total`` (internally renamed ``foo``) is still found under ``foo_total``.
    """
    existing = REGISTRY._names_to_collectors.get(name)
    if existing is not None:
        return existing
    return factory(name, documentation, labelnames, **kwargs)


def _gauge(name, documentation, labelnames=()):
    """Idempotent Gauge factory. See :func:`_collector`."""
    return _collector(Gauge, name, documentation, labelnames)


# --- Archetype Drift Metrics ---
ARCHETYPE_DRIFT_INTENSITY = _gauge(
    "animetix_mlops_archetype_drift_intensity",
    "Intensity of the user archetype drift",
    ["user_id", "archetype_id"],
)

# --- Reasoning Model Stability Metrics ---
MODEL_REASONING_CONFIDENCE = _gauge(
    "animetix_mlops_reasoning_stability_confidence",
    "Confidence score of the reasoning model reasoning",
)

MODEL_REASONING_ENTROPY = _gauge(
    "animetix_mlops_reasoning_stability_entropy",
    "Average entropy of the reasoning model output tokens",
)

MODEL_REASONING_PERPLEXITY = _gauge(
    "animetix_mlops_reasoning_stability_perplexity",
    "Perplexity of the reasoning model output",
)

# --- Garde-fou : etage CPU de pre-filtrage ---
# Design : docs/plans/2026-08-07-guardchain-cpu-prefilter-design.md sections 7.1
# et 4.5 bis.
#
# Le rapport `clear / total` de ce compteur EST la verification de la promesse
# du papier (« 80 % du trafic absorbe ») sur NOTRE trafic — le banc l'a mesure a
# 89,5 % sur le corpus, ce compteur dira ce qu'il vaut en production.
#
# Le meme nombre porte une seconde lecture, decidee par l'arbitrage humain du
# 2026-08-08 : un verdict `clear` saute TOUTE la moderation, donc aussi les
# quatre categories que le classifieur n'a jamais apprises (haine, spoiler,
# contenu inapproprie, risque d'hallucination). `clear / total` est donc AUSSI
# la mesure du volume expose a ce risque accepte.
#
# `mode` est un label a part entiere et non un prefixe colle a la bande : en
# mode `shadow` on compte des bandes qu'on n'a PAS appliquees, et les melanger
# aux decisions reelles fausserait exactement le rapport ci-dessus.
GUARDRAIL_CPU_BAND = _collector(
    Counter,
    "animetix_guardrail_cpu_band_total",
    "CPU pre-filter decisions, by calling path, band and stage mode",
    ["path", "band", "mode"],
)

# Buckets explicites, en MILLISECONDES. Ceux par defaut de `prometheus_client`
# vont de 0,005 a 10 — des SECONDES : une classification CPU de 2 ms y tomberait
# dans le meme bucket qu'une de 9 s. L'histogramme serait enregistre et
# illisible, ce qui est la pire des deux pannes puisqu'il aurait l'air de
# fonctionner. `+Inf` est ajoute par la librairie.
GUARDRAIL_CPU_LATENCY = _collector(
    Histogram,
    "animetix_guardrail_cpu_latency_ms",
    "CPU pre-filter classification latency in milliseconds",
    ["model_id"],
    buckets=(0.5, 1.0, 2.5, 5.0, 10.0, 25.0, 50.0, 100.0, 250.0, 500.0, 1000.0),
)
