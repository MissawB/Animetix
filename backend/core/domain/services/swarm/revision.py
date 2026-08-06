# -*- coding: utf-8 -*-
"""Second tour : les agents voient le décompte et révisent, ou tiennent.

C'est ce tour qui produit le signal que le papier exploite — sans révision, on
ne peut pas distinguer un dissident convaincu d'un dissident qui aurait cédé.
"""

import logging
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field

logger = logging.getLogger("animetix.swarm.sentinel")


class SwarmRevisionVotes(BaseModel):
    votes: Dict[str, float] = Field(
        ...,
        description="Vote révisé (0.0-1.0) de chaque expert après avoir vu le décompte.",
    )


def run_revision_round(
    engine: Optional[Any],
    *,
    fact: str,
    media: str,
    roles: Dict[str, str],
    round1_votes: Dict[str, float],
    consensus_score: float,
) -> Optional[Dict[str, float]]:
    """Renvoie les votes des agents ayant réellement répondu au tour 2, ou
    `None` si le tour n'a produit AUCUN signal exploitable (moteur absent,
    appel en échec, réponse d'un type inattendu, `votes` absent ou non-dict, ou
    dict vide une fois les votes hors bornes filtrés).

    ATTENTION — corrigé le 2026-08-06 après revue : `None` et `{}` ne sont PAS
    interchangeables pour l'appelant. La version précédente rendait `{}` dans
    tous ces cas et documentait ça comme « inoffensif » ; c'était l'inverse.
    L'appelant (`MinoritySentinel.review`) fait retomber un agent absent sur
    son vote du tour 1, donc un `drift` de zéro — ce qui se lit comme « il a
    tenu sa position » et déclenche un renversement. Un simple timeout du
    brain suffisait à transformer silencieusement une acceptation en rejet,
    sur un endpoint facturé, le scénario de panne étant indiscernable du
    scénario nominal. `None` porte l'information « aucun agent n'a réellement
    répondu » ; un dict (même partiel) porte « ces agents-là ont répondu », ce
    qui permet à `AgentVote.revised` de distinguer un silence d'une conviction.
    """
    if engine is None:
        return None

    # On donne le SCORE agrégé, jamais le détail nominatif des votes : on veut
    # mesurer la pression du groupe, pas déclencher des alliances entre agents.
    # Itère sur `round1_votes` (les agents qui ont RÉELLEMENT voté au tour 1),
    # jamais sur `roles` : si `roles` contient plus d'agents que l'essaim réel,
    # itérer dessus fabriquerait « ton vote au tour 1 : 0.0 » pour un agent qui
    # n'a jamais voté -- de la donnée inventée dans un prompt qui décide d'un
    # renversement.
    tally = "\n".join(
        f"- {agent} : {roles.get(agent, 'expert généraliste')} — ton vote au tour 1 : {vote}"
        for agent, vote in round1_votes.items()
    )
    prompt = (
        f"Second tour de délibération d'un essaim d'experts.\n\n"
        f"Œuvre : '{media}'\n"
        f'Fait : "{fact}"\n\n'
        f"Score de consensus du tour 1 : {consensus_score}\n\n"
        f"Experts et leur vote initial :\n{tally}\n\n"
        f"Chaque expert relit le fait en connaissant ce score. Il peut MAINTENIR "
        f"son vote à l'identique, ou le réviser s'il juge s'être trompé.\n"
        f"Ne révise PAS un vote seulement parce qu'il s'écarte du consensus : un "
        f"désaccord fondé a plus de valeur qu'un ralliement.\n\n"
        f"Retourne un objet JSON contenant le vote révisé de chaque expert dans "
        f"le champ 'votes'."
    )

    try:
        result = engine.generate_structured(
            prompt=prompt,
            response_model=SwarmRevisionVotes,
            system_prompt="Tu arbitres le second tour d'un essaim d'experts.",
        )
        if isinstance(result, dict):
            raw = result.get("votes")
        else:
            raw = getattr(result, "votes", None)
        if not isinstance(raw, dict):
            return None
        # Un vote hors [0,1] est une réponse cassée : on le laisse tomber plutôt
        # que de le rogner, sinon on fabriquerait une conviction qui n'existe pas.
        filtered = {
            agent: float(vote)
            for agent, vote in raw.items()
            if isinstance(vote, (int, float)) and 0.0 <= float(vote) <= 1.0
        }
        # Vide après filtrage == aucun signal exploitable == même cas que `None`.
        return filtered or None
    except Exception as exc:
        logger.warning(
            "Tour de révision indisponible (%s) : aucun signal observé, le "
            "sentinel ne pourra pas renverser.",
            exc,
        )
        return None
