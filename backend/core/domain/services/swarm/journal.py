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

# Logger DÉDIÉ, distinct de celui des avertissements ci-dessus : un sink Cloud
# Logging → BigQuery se filtre par nom, donc ces lignes doivent être isolables
# du reste du bruit applicatif.
journal_logger = logging.getLogger("animetix.swarm.sentinel.journal")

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
            ligne = json.dumps(entry, ensure_ascii=False)

            # LA destination durable, et c'est la moitié qui manquait.
            #
            # Le fichier écrit plus bas sert l'inspection locale, mais en
            # production `SWARM_SENTINEL_JOURNAL` pointe `/tmp`, un tmpfs EN
            # RAM attaché à l'instance Cloud Run : il meurt à chaque
            # scale-down — à ce niveau de trafic, chaque période creuse — et
            # deux instances concurrentes tiennent deux journaux disjoints qui
            # ne se rejoignent jamais. Le corpus promis par le §7 n'existait
            # donc pas, et le passage de `shadow` à `active` (§8) restait
            # indécidable sur données faute de pouvoir compter les
            # `would_flip`.
            #
            # Cloud Run remonte la sortie standard dans Cloud Logging sans
            # aucune configuration : ces lignes survivent à l'instance, sont
            # interrogeables, et un sink BigQuery peut être branché plus tard
            # SANS toucher à ce code.
            #
            # Émis AVANT l'écriture fichier, délibérément : si le disque
            # échoue (lecture seule, chemin illisible, quota), la ligne
            # durable est déjà partie — c'est l'inverse qui perdrait la
            # donnée.
            journal_logger.info(ligne)

            directory = os.path.dirname(self.path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as handle:
                handle.write(ligne + "\n")
        except Exception as exc:
            logger.warning("Journal du sentinel indisponible (%s).", exc)
