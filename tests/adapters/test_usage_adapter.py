import pytest
from adapters.persistence.django_usage_adapter import DjangoUsageAdapter
from animetix.models import AITokenUsage
from django.contrib.auth.models import User
from django.utils import timezone


@pytest.mark.django_db
def test_check_quota_within_limits():
    user = User.objects.create_user(username="testuser_within")
    adapter = DjangoUsageAdapter()

    # Free tier limits: 50000 tokens, 30 requests
    # Log some usage
    adapter.log_usage(
        engine="gpt-3.5-turbo", input_tokens=1000, output_tokens=1000, user_id=user.id
    )

    assert adapter.check_quota(user.id, "free") is True


@pytest.mark.django_db
def test_check_quota_exceed_tokens():
    user = User.objects.create_user(username="testuser_tokens")
    adapter = DjangoUsageAdapter()

    # Free tier limit: 50000 tokens
    # Total tokens = 30000 + 20001 = 50001
    adapter.log_usage(
        engine="gpt-3.5-turbo", input_tokens=30000, output_tokens=20001, user_id=user.id
    )

    assert adapter.check_quota(user.id, "free") is False


@pytest.mark.django_db
def test_check_quota_exceed_requests():
    user = User.objects.create_user(username="testuser_requests")
    adapter = DjangoUsageAdapter()

    # Free tier limit: 30 requests
    for _ in range(30):
        adapter.log_usage(
            engine="gpt-3.5-turbo", input_tokens=1, output_tokens=1, user_id=user.id
        )

    # 30 requests is exactly the limit. The implementation says `used_requests >= limits['daily_requests']`.
    # Let's check if 30th request is allowed.
    # If used_requests is 30, it returns False.
    assert adapter.check_quota(user.id, "free") is False


@pytest.mark.django_db
def test_check_quota_reset_next_day():
    user = User.objects.create_user(username="testuser_reset")
    adapter = DjangoUsageAdapter()

    # Log usage for yesterday
    yesterday = timezone.now() - timezone.timedelta(days=1)
    usage = AITokenUsage.objects.create(
        user=user, engine="gpt-3.5-turbo", total_tokens=100000, cost_estimate=1.0
    )
    # Manually set created_at because auto_now_add=True makes it hard to change on create
    AITokenUsage.objects.filter(id=usage.id).update(created_at=yesterday)

    # Should be True for today as yesterday's usage doesn't count
    assert adapter.check_quota(user.id, "free") is True


@pytest.mark.django_db
def test_check_quota_different_tiers():
    user = User.objects.create_user(username="testuser_tiers")
    adapter = DjangoUsageAdapter()

    # Log 60000 tokens (Exceeds free limit 50000, but within premium 1000000)
    adapter.log_usage(
        engine="gpt-3.5-turbo", input_tokens=30000, output_tokens=30000, user_id=user.id
    )

    assert adapter.check_quota(user.id, "free") is False
    assert adapter.check_quota(user.id, "premium") is True


@pytest.mark.django_db
def test_usage_summary_is_per_user_per_day_with_the_tier_limits():
    """Ce que la page « Consommation IA » lit : le jour en cours, l'historique
    par jour (zéros compris) et les limites du palier — pour CE membre seul."""
    import datetime as dt

    user = User.objects.create_user(username="summary_user")
    other = User.objects.create_user(username="summary_other")
    adapter = DjangoUsageAdapter()
    adapter.log_usage(engine="e", input_tokens=600, output_tokens=400, user_id=user.id)
    adapter.log_usage(
        engine="e", input_tokens=1500, output_tokens=1500, user_id=user.id
    )
    adapter.log_usage(engine="e", input_tokens=50, output_tokens=50, user_id=other.id)
    adapter.log_usage(engine="e", input_tokens=250, output_tokens=250, user_id=user.id)
    hier = AITokenUsage.objects.filter(user=user).latest("pk")
    AITokenUsage.objects.filter(pk=hier.pk).update(
        created_at=timezone.now() - dt.timedelta(days=1)
    )

    summary = adapter.get_usage_summary(user.id, tier="free", days=3)

    assert summary["tier"] == "free"
    assert summary["limits"] == {"daily_tokens": 50000, "daily_requests": 30}
    assert summary["usage_today"]["tokens"] == 4000
    assert summary["usage_today"]["requests"] == 2
    assert summary["usage_today"]["tokens_percent"] == 8.0
    assert summary["usage_today"]["requests_percent"] == 6.67  # arrondi au centième
    assert [p["tokens"] for p in summary["history"]] == [0, 500, 4000]
    assert [p["requests"] for p in summary["history"]] == [0, 1, 2]
    assert summary["history"][-1]["date"] == timezone.now().date().isoformat()
