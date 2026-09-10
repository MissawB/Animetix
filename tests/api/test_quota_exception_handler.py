"""Un quota atteint est une condition NORMALE, pas une panne serveur.

`LLMService.generate` leve `QuotaExceededError` quand l'utilisateur a epuise
son quota IA quotidien (`usage_port.check_quota`). Aucune vue ne l'attrapait, et
il n'existait aucun gestionnaire global : elle tombait donc dans le
`except Exception` des vues, qui rend **500 Internal Server Error** avec
« Internal server error ».

Deux consequences, et la seconde est la pire :

- l'utilisateur lit « erreur interne » la ou il devrait lire « revenez demain » ;
- cote exploitation, une limite atteinte est comptee comme une panne. Un tableau
  de bord d'erreurs 5xx melange donc du fonctionnement normal a de vrais
  incidents, et le bruit finit par masquer le signal.

Le mapping correct est **429 Too Many Requests**, et il est unique : cette
exception n'a pas d'autre traduction HTTP raisonnable. C'est pourquoi elle est
traitee par un gestionnaire GLOBAL plutot que rattrapee vue par vue -- sinon
chaque nouvelle route payante devrait y penser, et celle qui oublierait
rendrait un 500 sans que rien ne le signale.
"""

import pytest
from core.domain.entities.exceptions import QuotaExceededError
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.views import APIView


@pytest.fixture
def gestionnaire():
    from animetix.api.exception_handlers import domain_exception_handler

    return domain_exception_handler


def test_un_quota_atteint_devient_429_et_non_500(gestionnaire):
    reponse = gestionnaire(QuotaExceededError("limite atteinte"), {"view": APIView()})

    assert reponse is not None, "l'exception doit etre traduite, pas laissee filer"
    assert reponse.status_code == status.HTTP_429_TOO_MANY_REQUESTS


def test_le_message_de_l_exception_atteint_l_utilisateur(gestionnaire):
    """Le service dit « You have reached your daily AI limit. » : ce texte est
    utile, l'ecraser par un generique reviendrait a reintroduire le probleme."""
    reponse = gestionnaire(
        QuotaExceededError("You have reached your daily AI limit."),
        {"view": APIView()},
    )

    assert "daily AI limit" in str(reponse.data)


def test_les_autres_exceptions_gardent_le_comportement_de_DRF(gestionnaire):
    """Garde de direction : sans lui, un gestionnaire qui traduirait TOUT en 429
    satisferait les deux tests ci-dessus et casserait toute l'API."""
    reponse = gestionnaire(NotFound("absent"), {"view": APIView()})

    assert reponse is not None
    assert reponse.status_code == status.HTTP_404_NOT_FOUND


def test_une_exception_inconnue_reste_non_traitee(gestionnaire):
    """DRF rend `None` pour ce qu'il ne connait pas, ce qui laisse Django
    produire son 500. Traduire l'inconnu masquerait de vrais bugs."""
    assert gestionnaire(ValueError("bug applicatif"), {"view": APIView()}) is None


def test_le_gestionnaire_est_bien_celui_que_DRF_utilise():
    """Un gestionnaire correct mais non branche ne sert a rien -- c'est le mode
    d'echec que ce depot rencontre en boucle."""
    from django.conf import settings

    assert (
        settings.REST_FRAMEWORK.get("EXCEPTION_HANDLER")
        == "animetix.api.exception_handlers.domain_exception_handler"
    )
