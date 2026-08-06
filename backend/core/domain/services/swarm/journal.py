# -*- coding: utf-8 -*-
"""Journal JSONL des examens du sentinel.

C'est le corpus d'entraînement du futur classifieur (cf. spec §7) : il se
constitue en produisant de la valeur, sans chantier d'annotation dédié.
"""

import dataclasses
import hashlib
import json
import logging
import os
from datetime import datetime, timezone

from .debate import DebateFingerprint, DebateTrace

logger = logging.getLogger("animetix.swarm.sentinel")

DEFAULT_JOURNAL_PATH = "data/mlops/datasets/swarm_sentinel.jsonl"


class SentinelJournal:
    def __init__(self, path: str = DEFAULT_JOURNAL_PATH):
        self.path = path

    def record(
        self,
        trace: DebateTrace,
        fingerprint: DebateFingerprint,
        *,
        flipped: bool,
        mode: str,
    ) -> None:
        """N'élève jamais : un journal indisponible ne doit pas casser un consensus."""
        try:
            entry = {
                "ts": datetime.now(timezone.utc).isoformat(),
                "mode": mode,
                "media": trace.media,
                # Le fait n'est pas recopié : le hash suffit à dédupliquer et à
                # recoller un cas au moment de l'annotation, sans dupliquer du
                # contenu déjà stocké ailleurs.
                "fact_hash": hashlib.sha256(trace.fact.encode("utf-8")).hexdigest()[
                    :16
                ],
                "consensus_score": trace.consensus_score,
                "threshold": trace.threshold,
                "accepted": trace.accepted,
                "flipped": flipped,
                "fingerprint": dataclasses.asdict(fingerprint),
                "votes": [dataclasses.asdict(v) for v in trace.votes],
            }
            directory = os.path.dirname(self.path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except Exception as exc:
            logger.warning("Journal du sentinel indisponible (%s).", exc)
