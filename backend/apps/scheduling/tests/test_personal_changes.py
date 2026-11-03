"""Owner-routed updates and inbound Google changes for personal consultations."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from django.contrib.auth import get_user_model

from apps.accounts.models import GoogleCalendarConnection
from apps.core.errors import DomainError
from apps.integrations import providers
from apps.integrations.calendar import EventDraft, FakeCalendar
from apps.integrations.errors import ProviderNotFound, ProviderUnavailable
from apps.integrations.google_calendar import CalendarAuthorizationRequired
from apps.scheduling import services
from apps.scheduling.models import Appointment

pytestmark = pytest.mark.django_db
START = datetime(2026, 9, 26, 9, tzinfo=UTC)


@pytest.fixture
def personal(staff, contact, monkeypatch):
    connection = GoogleCalendarConnection.objects.create(
        user=staff,
        google_subject="fictional-owner",
        account_email="owner@example.invalid",
        refresh_token="fictional-refresh",
        scopes="calendar.events",
    )
    provider = FakeCalendar()
    provider.list_calendars = lambda: [
        {"id": "primary-owner", "primary": True, "accessRole": "owner"}
    ]
    monkeypatch.setattr(providers, "calendar_for_connection", lambda row: provider)
    row = services.book_appointment(
        contact_id=contact.id,
        calendar_id=None,
        starts_at=START,
        ends_at=START + timedelta(minutes=30),
        client_request_key=uuid4(),
        actor=staff,
    )
    monkeypatch.setattr(providers, "calendar", lambda: pytest.fail("clinic grant used"))
    return row, connection, provider


def test_reschedule_and_cancel_use_original_personal_event(personal, staff):
    row, _, provider = personal
    event_id = row.google_event_id
    moved = services.reschedule_appointment(
        appointment=row,
        starts_at=START + timedelta(hours=1),
        ends_at=START + timedelta(hours=1, minutes=30),
        expected_version=1,
        actor=staff,
    )
    assert moved.google_event_id == event_id
    assert (
        provider.get_event(calendar_id="primary-owner", event_id=event_id).starts_at
        == moved.starts_at
    )
    cancelled = services.cancel_appointment(
        appointment=moved,
        expected_version=2,
        actor=staff,
        reason="Pedido de teste",
    )
    assert cancelled.state == "CANCELLED"
    assert provider.get_event(calendar_id="primary-owner", event_id=event_id).cancelled


def test_direct_google_move_and_cancel_reconcile_into_backend(personal):
    row, _, provider = personal
    event = provider.get_event(calendar_id="primary-owner", event_id=row.google_event_id)
    provider.update_event(
        calendar_id="primary-owner",
        event_id=event.event_id,
        etag=event.etag,
        draft=EventDraft(
            title="Consulta",
            starts_at=START + timedelta(hours=2),
            ends_at=START + timedelta(hours=2, minutes=30),
            time_zone=row.time_zone,
            description="",
        ),
    )
    assert services.sync_personal_appointments() == 1
    row.refresh_from_db()
    assert row.starts_at == START + timedelta(hours=2)
    event = provider.get_event(calendar_id="primary-owner", event_id=row.google_event_id)
    provider.cancel_event(calendar_id="primary-owner", event_id=event.event_id, etag=event.etag)
    assert services.sync_personal_appointments() == 1
    row.refresh_from_db()
    assert row.state == "CANCELLED"
    assert row.history.filter(event_type="UPDATED_FROM_GOOGLE").count() == 2


def test_reconnected_different_account_cannot_receive_personal_change(personal, staff):
    row, connection, provider = personal
    connection.google_subject = "fictional-other"
    connection.save(update_fields=["google_subject"])
    with pytest.raises(DomainError):
        services.cancel_appointment(appointment=row, expected_version=1, actor=staff)
    assert not provider.get_event(
        calendar_id="primary-owner", event_id=row.google_event_id
    ).cancelled


def test_uncertain_personal_reschedule_recovers_same_event(personal, staff, monkeypatch):
    row, _, provider = personal
    update = provider.update_event

    def update_then_timeout(**kwargs):
        update(**kwargs)
        raise ProviderUnavailable("timeout")

    monkeypatch.setattr(provider, "update_event", update_then_timeout)
    with pytest.raises(DomainError):
        services.reschedule_appointment(
            appointment=row,
            starts_at=START + timedelta(hours=1),
            ends_at=START + timedelta(hours=1, minutes=30),
            expected_version=1,
            actor=staff,
        )
    row.refresh_from_db()
    assert row.pending_change and row.sync_state == "FAILED"
    monkeypatch.setattr(provider, "update_event", update)
    restored = services.retry_appointment(appointment=row, expected_version=1, actor=staff)
    assert restored.sync_state == "SYNCED" and restored.version == 2
    assert restored.history.filter(event_type="RESCHEDULED").count() == 1


def test_personal_appointment_can_expire_without_clinic_calendar(personal):
    row, _, _ = personal
    assert services.expire_past_appointments(now=START + timedelta(days=1)) == 1
    row.refresh_from_db()
    assert row.state == "EXPIRED"


def test_uncertain_personal_cancel_recovers_after_google_delete(personal, staff, monkeypatch):
    row, _, provider = personal
    cancel = provider.cancel_event

    def cancel_then_timeout(**kwargs):
        cancel(**kwargs)
        raise ProviderUnavailable("timeout")

    monkeypatch.setattr(provider, "cancel_event", cancel_then_timeout)
    with pytest.raises(DomainError):
        services.cancel_appointment(appointment=row, expected_version=1, actor=staff)
    row.refresh_from_db()
    assert row.pending_change and row.sync_state == "FAILED"
    monkeypatch.setattr(
        provider, "get_event", lambda **kwargs: (_ for _ in ()).throw(ProviderNotFound())
    )
    restored = services.retry_appointment(appointment=row, expected_version=1, actor=staff)
    assert restored.state == "CANCELLED" and restored.version == 2
    assert restored.history.filter(event_type="CANCELLED").count() == 1


def test_revoked_owner_does_not_stop_other_personal_sync(personal, contact, monkeypatch):
    _, revoked_connection, revoked_provider = personal
    other = get_user_model().objects.create_user(username="fictional-other-staff")
    other_connection = GoogleCalendarConnection.objects.create(
        user=other,
        google_subject="fictional-other",
        account_email="other@example.invalid",
        refresh_token="fictional-other-token",
        scopes="calendar.events",
    )
    other_provider = FakeCalendar()
    key = uuid4()
    event = other_provider.create_event(
        calendar_id="other-primary",
        request_key=key,
        draft=EventDraft("Consulta", START, START + timedelta(minutes=30), "Europe/Lisbon", ""),
    )
    row = Appointment.objects.create(
        personal_connection=other_connection,
        google_subject_at_booking="fictional-other",
        personal_google_calendar_id="other-primary",
        contact=contact,
        created_by=other,
        starts_at=START,
        ends_at=START + timedelta(minutes=30),
        client_request_key=key,
        google_event_id=event.event_id,
        google_etag=event.etag,
        sync_state="SYNCED",
    )
    other_provider.update_event(
        calendar_id="other-primary",
        event_id=event.event_id,
        etag=event.etag,
        draft=EventDraft(
            "Consulta",
            START + timedelta(hours=2),
            START + timedelta(hours=2, minutes=30),
            "Europe/Lisbon",
            "",
        ),
    )

    def denied(**kwargs):
        raise CalendarAuthorizationRequired()

    monkeypatch.setattr(revoked_provider, "get_event", denied)
    monkeypatch.setattr(
        providers,
        "calendar_for_connection",
        lambda connection: (
            revoked_provider if connection.id == revoked_connection.id else other_provider
        ),
    )
    assert services.sync_active_calendars() == 0
    row.refresh_from_db()
    revoked_connection.refresh_from_db()
    assert row.starts_at == START + timedelta(hours=2)
    assert revoked_connection.state == GoogleCalendarConnection.State.RECONNECT_REQUIRED
