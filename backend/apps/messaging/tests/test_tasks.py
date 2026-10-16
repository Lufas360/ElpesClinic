from datetime import UTC, datetime, timedelta

import pytest

from apps.messaging import services
from apps.messaging.models import WebhookDelivery
from apps.messaging.tasks import purge_webhook_payloads, reconcile_interrupted_dispatches

pytestmark = pytest.mark.django_db
NOW = datetime(2026, 9, 24, 9, 0, tzinfo=UTC)  # R-TIME reference date


def delivery(key, state, processed_ago):
    return WebhookDelivery.objects.create(
        provider="META_WHATSAPP",
        dedupe_key=key,
        payload={"x": 1},
        state=state,
        received_at=NOW,
        processed_at=NOW - processed_ago,
    )


def test_processed_payloads_are_purged_after_30_days_only():
    delivery("old", "PROCESSED", timedelta(days=30, seconds=1))
    delivery("boundary", "PROCESSED", timedelta(days=30))
    delivery("ignored", "IGNORED", timedelta(days=31))
    delivery("failed", "FAILED", timedelta(days=40))

    assert services.purge_webhook_payloads(now=NOW) == 2

    payloads = {d.dedupe_key: d.payload for d in WebhookDelivery.objects.all()}
    assert payloads == {"old": None, "boundary": {"x": 1}, "ignored": None, "failed": {"x": 1}}


def test_the_task_only_delegates_with_the_current_time(monkeypatch):
    calls = []
    monkeypatch.setattr(services, "purge_webhook_payloads", lambda *, now: calls.append(now) or 7)

    assert purge_webhook_payloads.call() == 7
    assert len(calls) == 1 and calls[0].tzinfo is not None


def test_interrupted_dispatch_task_only_delegates_with_the_current_time(monkeypatch):
    calls = []
    monkeypatch.setattr(
        services, "reconcile_interrupted_dispatches", lambda *, now: calls.append(now) or 3
    )

    assert reconcile_interrupted_dispatches.call() == 3
    assert len(calls) == 1 and calls[0].tzinfo is not None


def test_the_webhook_task_loads_the_stored_delivery_and_processes_it(monkeypatch):
    stored = delivery("entry-9", "RECEIVED", timedelta(0))
    processed = []
    monkeypatch.setattr(services, "process_webhook", lambda *, delivery: processed.append(delivery))

    services.process_stored_webhook(delivery_id=stored.id)

    assert processed == [stored]
