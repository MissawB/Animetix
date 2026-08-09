"""Journal de sécurité exposé aux administrateurs — `mlops/safety/events/`.

C'est la lecture que fait un opérateur pendant le mode ombre, l'étape 3
OBLIGATOIRE du déploiement de l'étage CPU de pré-filtrage. Vue de cette route,
une ligne d'ombre et une ligne appliquée se ressemblent beaucoup : toutes deux
ont un `event_type="input"`, et la ligne d'ombre porte `action="none"` — ce que
porte aussi n'importe quel événement anodin. Sans le drapeau, les distinguer
imposerait de lire `reasoning` à l'œil.
"""

import pytest
from animetix.models import AISafetyEvent
from django.contrib.auth.models import User
from django.urls import reverse


@pytest.fixture
def admin_client(api_client):
    api_client.force_authenticate(
        User(username="ops", is_staff=True, is_superuser=True)
    )
    return api_client


@pytest.mark.django_db
def test_safety_events_expose_the_shadow_flag(admin_client):
    AISafetyEvent.objects.create(
        event_type="input",
        action="block",
        reasoning="stage=cpu_prefilter path=chat",
        shadow=False,
    )
    AISafetyEvent.objects.create(
        event_type="input",
        action="none",
        reasoning="stage=cpu_prefilter mode=shadow band=block would_block=1",
        shadow=True,
    )

    resp = admin_client.get(reverse("api_safety_events"))
    assert resp.status_code == 200, resp.content

    payload = resp.json()
    rows = payload["results"] if isinstance(payload, dict) else payload
    by_action = {r["action"]: r for r in rows}

    assert by_action["block"]["shadow"] is False
    assert by_action["none"]["shadow"] is True


@pytest.mark.django_db
def test_safety_events_stay_admin_only(api_client):
    """Le journal contient le texte utilisateur ayant déclenché un blocage."""
    resp = api_client.get(reverse("api_safety_events"))
    assert resp.status_code in (401, 403)
