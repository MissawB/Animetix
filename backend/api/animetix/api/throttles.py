"""Throttles à deux vitesses.

Historique : les seuls rates étaient des caps journaliers (anon 100/day,
user 1000/day) — inefficaces contre les rafales, et si agressifs sur les jeux
CPU qu'ils étaient désactivés (`throttle_classes = []`), supprimant TOUTE
protection. On ajoute des limites par minute et un throttle dédié aux jeux CPU.
"""

from rest_framework.settings import api_settings
from rest_framework.throttling import (
    AnonRateThrottle,
    ScopedRateThrottle,
    SimpleRateThrottle,
    UserRateThrottle,
)


def scoped_on_top_of_defaults() -> list:
    """`throttle_classes` d'une vue qui AJOUTE un scope horaire (`gpu`,
    `llm_turn`) sans perdre les défauts (1000/j, 120/min).

    Écrire `throttle_classes = [ScopedRateThrottle]` remplace les défauts : le
    cap journalier disparaît, et 180/h × 24 dépasse 1000/j. Les labos ont pris
    ce raccourci avec `gpu` (30/h, plus strict que tout, donc sans effet) ; les
    routes hors labos passent par ici. Garde : `test_throttles.py`.
    """
    return [*api_settings.DEFAULT_THROTTLE_CLASSES, ScopedRateThrottle]


class BurstAnonRateThrottle(AnonRateThrottle):
    """Plafond anti-rafale par minute pour les anonymes (en plus du cap /day)."""

    scope = "anon_burst"


class BurstUserRateThrottle(UserRateThrottle):
    """Plafond anti-rafale par minute pour les authentifiés (en plus du /day)."""

    scope = "user_burst"


class BxCreditThrottle(SimpleRateThrottle):
    """Plafond dédié aux endpoints qui CRÉDITENT des Bx.

    Les défauts DRF (`user 1000/day`, `user_burst 120/min`) sont partagés entre
    toutes les vues : ils autorisaient 120 crédits par minute sur un endpoint
    créateur de monnaie. Un scope à part rend la limite explicite et
    indépendante du trafic de lecture.

    Défense en profondeur seulement : un throttle vit dans le cache, donc un
    vidage de cache le remet à zéro. La vraie limite de `refill_quota` est son
    cooldown en base (cf. `berrix_economy.DAILY_GRANT_COOLDOWN_HOURS`).

    Même choix que CpuGameThrottle : SimpleRateThrottle et non
    ScopedRateThrottle, qui réécrirait le scope depuis `view.throttle_scope`.
    """

    scope = "bx_credit"

    def get_cache_key(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return None  # ces vues exigent déjà un compte
        return self.cache_format % {"scope": self.scope, "ident": request.user.pk}


class CpuGameThrottle(SimpleRateThrottle):
    """Throttle par minute pour les jeux CPU AllowAny.

    Hérite de SimpleRateThrottle (pas ScopedRateThrottle) : ce dernier réécrit
    self.scope depuis view.throttle_scope à chaque requête, ce qui annulerait le
    throttle sur des vues qui ne déclarent pas throttle_scope. On fixe donc le
    scope ici et on identifie par utilisateur (si authentifié) ou par IP.
    """

    scope = "cpu_game"

    def get_cache_key(self, request, view):
        if request.user and request.user.is_authenticated:
            ident = request.user.pk
        else:
            ident = self.get_ident(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}
