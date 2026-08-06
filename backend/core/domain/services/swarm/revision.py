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
) -> Dict[str, float]:
    """Renvoie les votes révisés. `{}` sur toute défaillance : l'appelant retombe
    alors sur les votes du tour 1, ce qui rend le sentinel inoffensif."""
    if engine is None:
        return {}

    # On donne le SCORE agrégé, jamais le détail nominatif des votes : on veut
    # mesurer la pression du groupe, pas déclencher des alliances entre agents.
    tally = "\n".join(
        f"- {agent} : {roles.get(agent, 'expert généraliste')} — ton vote au tour 1 : {round1_votes.get(agent, 0.0)}"
        for agent in roles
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
            raw = result.get("votes", {}) or {}
        else:
            raw = getattr(result, "votes", None) or {}
        if not isinstance(raw, dict):
            return {}
        # Un vote hors [0,1] est une réponse cassée : on le laisse tomber plutôt
        # que de le rogner, sinon on fabriquerait une conviction qui n'existe pas.
        return {
            agent: float(vote)
            for agent, vote in raw.items()
            if isinstance(vote, (int, float)) and 0.0 <= float(vote) <= 1.0
        }
    except Exception as exc:
        logger.warning(
            "Tour de révision indisponible (%s) : votes du tour 1 conservés.", exc
        )
        return {}
