"""An event the app published belongs to its stored request, even when the create timed out."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
import time_machine
from django.contrib.auth import get_user_model

from apps.accounts.models import GoogleCalendarSelection
from apps.accounts.services import save_google_connection
from apps.contacts.models import Contact
from apps.core.errors import ConflictError, DomainError
from apps.integrations import providers
from apps.integrations.calendar import FakeCalendar
from apps.integrations.errors import ProviderUnavailable
from apps.scheduling import selectors, services
from apps.scheduling.models import Appointment, Calendar

pytestmark = pytest.mark.django_db
SHARED = "shared@example.invalid"
START = datetime(2026, 9, 25, 9, tzinfo=UTC)


@pytest.fixture(autouse=True)
def frozen_clock():
    with time_machine.travel(datetime(2026, 9, 24, 9, tzinfo=UTC), tick=False):
        yield


@pytest.fixture
def provider(monkeypatch):
    provider = FakeCalendar()
    monkeypatch.setattr(
        provider,
        "list_calendars",
        lambda: [{"id": SHARED, "primary": True, "accessRole": "owner"}],
        raising=False,
    )
    monkeypatch.setattr(providers, "calendar", lambda: provider)
    monkeypatch.setattr(providers, "calendar_for_connection", lambda connection: provider)
    return provider


@pytest.fixture
def colleagues():
    """Two staff members whose Google grants both select the same calendar."""
    rows = []
    for label in ("a", "b"):
        actor = get_user_model().objects.create_user(username=f"fictional-{label}")
        owner = save_google_connection(
            actor=actor,
            google_subject=f"fictional-{label}",
            account_email=f"{label}@example.invalid",
            refresh_token=f"fictional-{label}",
            scopes="calendar.events",
        )
        selection = GoogleCalendarSelection.objects.create(
            connection=owner, google_calendar_id=SHARED, label="Partilhado"
        )
        person = Contact.objects.create(display_name=f"Contacto {label}", source="MANUAL")
        rows.append((actor, owner, selection, person))
    return rows


def _time_out_once(provider, monkeypatch):
    create = provider.create_event

    def created_then_timed_out(**kwargs):
        create(**kwargs)
        raise ProviderUnavailable()

    monkeypatch.setattr(provider, "create_event", created_then_timed_out)
    return lambda: monkeypatch.setattr(provider, "create_event", create)


def test_colleague_cannot_import_uncertain_personal_booking(provider, colleagues, monkeypatch):
    (a, _, _, contact_a), (b, _, selection_b, contact_b) = colleagues
    restore = _time_out_once(provider, monkeypatch)
    booking = dict(
        contact_id=contact_a.id,
        calendar_id=None,
        starts_at=START,
        ends_at=START + timedelta(minutes=30),
        client_request_key=uuid.uuid4(),
        actor=a,
    )
    with pytest.raises(DomainError):
        services.book_appointment(**booking)
    assert Appointment.objects.get().google_event_id is None
    event = next(iter(provider.events[SHARED].values()))

    inventory = selectors.personal_reconciliation_inventory(
        start=START, end=START + timedelta(hours=1), user=b
    )
    assert inventory["items"] == []
    with pytest.raises(ConflictError):
        services.import_personal_google_event(
            calendar_id=selection_b.id,
            google_event_id=event.event_id,
            reviewed_etag=event.etag,
            contact_id=contact_b.id,
            actor=b,
        )

    restore()
    recovered = services.book_appointment(**booking)
    assert recovered.sync_state == "SYNCED"
    assert list(Appointment.objects.values_list("id", "google_event_id")) == [
        (recovered.id, event.event_id)
    ]


def test_uncertain_clinic_booking_is_not_offered_for_import(provider, staff, contact, monkeypatch):
    clinic = Calendar.objects.create(google_calendar_id=SHARED, label="Clínica")
    restore = _time_out_once(provider, monkeypatch)
    booking = dict(
        contact_id=contact.id,
        calendar_id=clinic.id,
        starts_at=START,
        ends_at=START + timedelta(minutes=30),
        client_request_key=uuid.uuid4(),
        actor=staff,
    )
    with pytest.raises(DomainError):
        services.book_appointment(**booking)
    event = next(iter(provider.events[SHARED].values()))

    inventory = selectors.reconciliation_inventory(start=START, end=START + timedelta(hours=1))
    assert all(item["status"] != "GOOGLE_ONLY" for item in inventory["items"])
    with pytest.raises(ConflictError):
        services.import_google_event(
            calendar_id=clinic.id,
            google_event_id=event.event_id,
            reviewed_etag=event.etag,
            contact_id=contact.id,
            actor=staff,
        )

    restore()
    assert services.book_appointment(**booking).google_event_id == event.event_id
    assert Appointment.objects.count() == 1


def test_booking_refuses_event_already_linked_elsewhere(provider, colleagues, monkeypatch):
    """Links made before claims existed must still never gain a second appointment."""
    (a, _, _, contact_a), (b, owner_b, _, contact_b) = colleagues
    restore = _time_out_once(provider, monkeypatch)
    booking = dict(
        contact_id=contact_a.id,
        calendar_id=None,
        starts_at=START,
        ends_at=START + timedelta(minutes=30),
        client_request_key=uuid.uuid4(),
        actor=a,
    )
    with pytest.raises(DomainError):
        services.book_appointment(**booking)
    event = next(iter(provider.events[SHARED].values()))
    legacy = Appointment.objects.create(
        personal_connection=owner_b,
        google_subject_at_booking=owner_b.google_subject,
        personal_google_calendar_id=SHARED,
        contact=contact_b,
        created_by=b,
        starts_at=START,
        ends_at=START + timedelta(minutes=30),
        client_request_key=uuid.uuid4(),
        google_event_id=event.event_id,
        google_recurring_event_id="",
        sync_state="SYNCED",
    )

    restore()
    with pytest.raises(DomainError):
        services.book_appointment(**booking)
    pending = Appointment.objects.exclude(id=legacy.id).get()
    assert (pending.google_event_id, pending.sync_error) == (None, "provider_conflict")


def test_colleague_cannot_import_uncertain_export(provider, colleagues, staff, monkeypatch):
    b, _, selection_b, contact_b = colleagues[1]
    old = Calendar.objects.create(google_calendar_id="old-test", label="Antigo", is_active=False)
    clinic = Calendar.objects.create(google_calendar_id=SHARED, label="Clínica")
    row = Appointment.objects.create(
        calendar=old,
        contact=contact_b,
        created_by=staff,
        starts_at=START,
        ends_at=START + timedelta(minutes=30),
        client_request_key=uuid.uuid4(),
        google_event_id="legacy-old",
        sync_state="SYNCED",
    )
    restore = _time_out_once(provider, monkeypatch)
    export = dict(
        appointment_id=row.id,
        expected_version=row.version,
        target_calendar_id=clinic.id,
        actor=staff,
    )
    with pytest.raises(DomainError):
        services.export_backend_appointment(**export)
    event = next(iter(provider.events[SHARED].values()))

    inventory = selectors.personal_reconciliation_inventory(
        start=START, end=START + timedelta(hours=1), user=b
    )
    assert inventory["items"] == []
    with pytest.raises(ConflictError):
        services.import_personal_google_event(
            calendar_id=selection_b.id,
            google_event_id=event.event_id,
            reviewed_etag=event.etag,
            contact_id=contact_b.id,
            actor=b,
        )

    restore()
    exported = services.export_backend_appointment(**export)
    assert (exported.calendar_id, exported.google_event_id) == (clinic.id, event.event_id)
    assert Appointment.objects.count() == 1
