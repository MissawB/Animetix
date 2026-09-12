"""La sonde ne doit jamais toucher une base autre que sqlite par defaut, et
ne doit jamais accorder plus que `is_staff` a son utilisateur (I1 de la revue
finale) : `.env` du checkout principal porte la `DATABASE_URL` de production."""

import pytest

from scripts.probe.labs_e2e import _db_is_safe, _prepare_probe_user


def test_refuses_a_non_sqlite_vendor(monkeypatch):
    from django.db import connection

    monkeypatch.setattr(connection, "vendor", "postgresql")
    assert _db_is_safe(allow_non_sqlite=False) is False


def test_accepts_sqlite(monkeypatch):
    from django.db import connection

    monkeypatch.setattr(connection, "vendor", "sqlite")
    assert _db_is_safe(allow_non_sqlite=False) is True


def test_accepts_non_sqlite_only_with_explicit_flag(monkeypatch):
    from django.db import connection

    monkeypatch.setattr(connection, "vendor", "postgresql")
    assert _db_is_safe(allow_non_sqlite=True) is True


@pytest.mark.django_db
def test_prepare_probe_user_grants_staff_not_superuser():
    _prepare_probe_user("probe", "test-secret")

    from django.contrib.auth.models import User

    user = User.objects.get(username="probe")
    assert user.is_staff is True
    assert user.is_superuser is False
