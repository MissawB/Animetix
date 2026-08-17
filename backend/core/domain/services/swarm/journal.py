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
from typing import Optional

from .debate import DebateFingerprint, DebateTrace

logger = logging.getLogger("animetix.swarm.sentinel")

DEFAULT_JOURNAL_PATH = "data/mlops/datasets/swarm_sentinel.jsonl"


class SentinelJournal:
    def __init__(self, path: Optional[str] = None):
        # Résolu à la CONSTRUCTION (pas à l'import) : un chemin relatif au CWD
        # est inutilisable sur un système de fichiers en lecture seule (Cloud
        # Run) ; `SWARM_SENTINEL_JOURNAL` permet de le pointer ailleurs sans
        # toucher au code, et la résolution tardive permet à un test de la
        # changer via `monkeypatch` avant d'instancier.
        # Ternaire et non `or` : mypy type `Optional[str] or str` en `str | None`
        # (il ne restreint pas la branche vraie), et le journal serait alors
        # « peut-être None » jusqu'à `open()`. Le ternaire, lui, est bien affiné.
        self.path: str = (
            path if path else os.getenv("SWARM_SENTINEL_JOURNAL", DEFAULT_JOURNAL_PATH)
        )

    def record(
        self,
        trace: DebateTrace,
        fingerprint: DebateFingerprint,
        *,
        flipped: bool,
        mode: str,
        would_flip: bool = False,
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
                # La DÉCISION du décideur, distincte de son application. En mode
                # shadow `flipped` vaut toujours False : sans ce champ, le corpus
                # ne dirait pas combien de fois la règle v1 aurait renversé, et
                # le passage à `active` (§8) resterait indécidable sur données.
                "would_flip": would_flip,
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
