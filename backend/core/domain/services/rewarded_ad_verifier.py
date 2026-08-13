"""Vérification serveur (SSV) d'une récompense de pub *rewarded*.

Règle : une pub AdSense n'est JAMAIS le déclencheur d'une récompense. La
récompense Bx est financée par un réseau REWARDED dédié (Google Ad Manager
rewarded units, ou un SSP tiers) qui, à la fin d'une pub réellement visionnée,
émet un JETON SIGNÉ. Le serveur DOIT vérifier ce jeton avant de créditer —
sinon n'importe qui peut appeler l'endpoint et se créditer des Bx.

Modes :
- **stub** (aucun réseau configuré, `REWARDED_ADS_PROVIDER` absent/"stub") :
  dev — le front joue un minuteur d'engagement sans vraie pub, le crédit est
  autorisé SANS jeton, **et seulement si l'appelant déclare être en
  développement** (`stub_autorise`). `REWARDED_ADS_PROVIDER` ne peut pas servir
  d'interrupteur de sécurité : on a de bonnes raisons de ne pas le poser en
  production tant qu'AdSense n'est pas validé (le poser exige un jeton et
  bloque la recharge). Le mode stub est donc l'état NORMAL de la production —
  d'où le garde-fou explicite.
- **réseau réel** (`REWARDED_ADS_PROVIDER` = un réseau) : un jeton signé valide
  devient OBLIGATOIRE ; tant que la vérification de signature n'est pas
  implémentée, on refuse par sécurité (fail-closed).
"""

import logging
import os

logger = logging.getLogger("animetix.billing")


def rewarded_ads_provider() -> str:
    """Réseau rewarded configuré (minuscules) ; "stub" si aucun."""
    return (os.getenv("REWARDED_ADS_PROVIDER") or "stub").strip().lower()


def verify_rewarded_ad(
    reward_token: str | None, *, stub_autorise: bool = False
) -> bool:
    """True si la récompense peut être créditée.

    - mode stub : autorisé sans jeton **uniquement si** `stub_autorise`.
    - réseau réel : jeton signé valide OBLIGATOIRE (fail-closed sinon).

    `stub_autorise` est fourni par l'appelant — en pratique `settings.DEBUG`.
    Ce module reste un service de domaine pur : il ne lit pas la configuration
    Django. Le défaut est `False` pour qu'un appelant qui oublie l'argument
    échoue fermé plutôt que de créditer.
    """
    provider = rewarded_ads_provider()

    if provider in ("", "stub"):
        if not stub_autorise:
            logger.warning(
                "Rewarded credit refused: mode stub hors developpement "
                "(aucun reseau rewarded configure, aucune preuve de visionnage)."
            )
            return False
        # Dev : pas de vraie pub → pas de SSV. On autorise le crédit.
        return True

    if not reward_token:
        logger.warning(
            "Rewarded credit refused: provider=%s mais aucun reward_token.", provider
        )
        return False

    # TODO(option A) : vérifier la signature du jeton auprès du réseau (SSV) —
    # p.ex. valider la signature Google Ad Manager, ou appeler l'API de
    # vérification du SSP. Tant que ce n'est pas implémenté, refuser (fail-closed)
    # pour ne jamais créditer sur un jeton non vérifié.
    logger.error(
        "Rewarded credit refused: provider=%s configuré mais SSV non implémentée.",
        provider,
    )
    return False
