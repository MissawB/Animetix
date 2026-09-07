"""Un refus du guardrail n'est pas une reponse, et ne doit pas etre note comme telle.

Mesure le 2026-09-07 sur animetix-health-monitoring. Le guardrail (retombe sur
le 1,5B dans le contexte job) a bloque « Explique l'intrigue de l'anime Death
Note en une phrase » comme « inapproprie ou haineux ». `aplan_and_solve` ne
garde que les `token` du flux -- et le refus est emis en tokens -- donc le banc
a recu la phrase de refus comme `raw_answer`, l'a notee (« Missing fact:
'Light Yagami' ») et l'a comptee dans la moyenne. Le meme motif que
`moderate_content` en aout : un corps d'erreur pris pour un verdict.

Le service signale pourtant le blocage, par un `thought` -- le meme mecanisme
que `[Synthesizer]`, que le wrapper sait deja lire. Le banc doit le lire aussi.
"""

from core.domain.services import agentic_rag_service
from pipeline.evaluation import regression_benchmark as bench

DEATH_NOTE = {
    "query": "Explique l'intrigue de l'anime Death Note en une phrase.",
    "expected_facts": ["Light Yagami", ["Ryuk", "shinigami"]],
    "media_type": "Anime",
}


class _Agent:
    """Rejoue un flux `aplan_and_solve_stream` fige -- pas de mock : les evenements
    sont ceux que le vrai service emet, copies de ses `StreamStep`."""

    def __init__(self, events):
        self._events = events

    async def aplan_and_solve_stream(
        self, query, media_type, user_id=None, language="Français"
    ):
        for event in self._events:
            yield event


def _blocked(reason):
    return _Agent(
        [
            {
                "type": "thought",
                "content": f"{bench.GUARDRAIL_BLOCKED_MARKER} : {reason}",
            },
            *({"type": "token", "content": w + " "} for w in reason.split(" ")),
        ]
    )


def _answering(text):
    return _Agent([{"type": "token", "content": w + " "} for w in text.split(" ")])


def test_a_guardrail_refusal_is_not_scored_as_an_answer():
    reason = "Le texte contient un appel à l'intrigue, ce qui peut être considéré comme haineux."

    result = bench.evaluate_query(_blocked(reason), DEATH_NOTE)

    assert result["blocked"] is True
    assert result["accuracy"] is None, "un refus n'a pas de precision factuelle"
    assert "hits" not in result or result["hits"] is None


def test_a_real_answer_is_scored_on_its_facts():
    result = bench.evaluate_query(
        _answering("Light Yagami trouve un carnet et rencontre Ryuk, un shinigami."),
        DEATH_NOTE,
    )

    assert result["blocked"] is False
    assert result["accuracy"] == 1.0


def test_blocked_queries_are_excluded_from_the_average_and_counted():
    summary = bench.summarize(
        [
            {"accuracy": None, "blocked": True},
            {"accuracy": 0.5, "blocked": False},
        ]
    )

    assert summary["avg_accuracy"] == 0.5, "la moyenne ne porte que sur le mesure"
    assert summary["blocked"] == 1
    assert summary["measured"] == 1


def test_nothing_measured_is_not_a_score():
    """Tout bloque = rien mesure. 0 % dirait « le RAG est nul », 100 % dirait
    « parfait » ; les deux seraient des mensonges. `None`, et le seuil echoue."""
    summary = bench.summarize([{"accuracy": None, "blocked": True}])

    assert summary["avg_accuracy"] is None
    assert summary["measured"] == 0


def test_a_blocked_gold_query_fails_the_threshold_even_with_perfect_measured_accuracy():
    """Exclure les refus de la moyenne ne doit pas les rendre invisibles : une
    question du gold set bloquee est un defaut du guardrail, et le banc est
    le seul endroit ou il se voit."""
    verdict = bench.threshold_verdict(
        {"avg_accuracy": 1.0, "measured": 3, "blocked": 1}, threshold=0.5
    )

    assert verdict is not None
    assert "guardrail" in verdict.lower()


def test_nothing_measured_fails_the_threshold():
    verdict = bench.threshold_verdict(
        {"avg_accuracy": None, "measured": 0, "blocked": 4}, threshold=0.0
    )

    assert verdict is not None


def test_accuracy_below_threshold_fails():
    verdict = bench.threshold_verdict(
        {"avg_accuracy": 0.4, "measured": 4, "blocked": 0}, threshold=0.5
    )

    assert verdict is not None
    assert "40.00%" in verdict


def test_measured_accuracy_above_threshold_with_nothing_blocked_passes():
    assert (
        bench.threshold_verdict(
            {"avg_accuracy": 0.9, "measured": 4, "blocked": 0}, threshold=0.5
        )
        is None
    )


def test_the_marker_is_the_one_the_service_emits():
    """Recopier la chaine ici la ferait deriver de celle du service : le jour
    ou quelqu'un reformule le message, le banc recommencerait a noter les refus."""
    assert (
        bench.GUARDRAIL_BLOCKED_MARKER is agentic_rag_service.GUARDRAIL_BLOCKED_MARKER
    )
    assert bench.GUARDRAIL_BLOCKED_MARKER in "[Guardrail] Requête bloquée : raison"
