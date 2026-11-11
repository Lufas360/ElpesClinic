"""Cross-grant imports serialize on the physical Google event, including private links."""

import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from django.contrib.auth import get_user_model
from django.db import close_old_connections, connection

from apps.accounts.models import GoogleCalendarSelection
from apps.accounts.services import save_google_connection
from apps.contacts.models import Contact
from apps.core.errors import ConflictError
from apps.integrations import providers
from apps.integrations.calendar import EventDraft, FakeCalendar
from apps.scheduling import services
from apps.scheduling.models import Appointment, Calendar

pytestmark = pytest.mark.django_db(transaction=True)
START = datetime(2026, 9, 24, 9, tzinfo=UTC)


@pytest.mark.parametrize("kind", ["clinic", "personal"])
def test_import_preserves_recurring_series_identity(kind, staff, contact, monkeypatch):
    owner = save_google_connection(
        actor=staff,
        google_subject="fictional-owner",
        account_email="owner@example.invalid",
        refresh_token="fictional-owner",
        scopes="calendar.events",
    )
    selection = GoogleCalendarSelection.objects.create(
        connection=owner, google_calendar_id="shared@example.invalid", label="Partilhado"
    )
    clinic = Calendar.objects.create(google_calendar_id="shared@example.invalid", label="Clínica")
    provider = FakeCalendar()
    request_key = uuid.uuid4()
    original = provider.create_event(
        calendar_id=clinic.google_calendar_id,
        request_key=request_key,
        draft=EventDraft("Consulta Fictícia", START, START + timedelta(minutes=30)),
    )
    event = replace(original, recurring_event_id="fictional-series")
    provider.restore_event(
        calendar_id=clinic.google_calendar_id, request_key=request_key, event=event
    )
    monkeypatch.setattr(providers, "calendar", lambda: provider)
    monkeypatch.setattr(providers, "calendar_for_connection", lambda connection: provider)
    function = (
        services.import_google_event if kind == "clinic" else services.import_personal_google_event
    )
    row = function(
        calendar_id=clinic.id if kind == "clinic" else selection.id,
        google_event_id=event.event_id,
        reviewed_etag=event.etag,
        contact_id=contact.id,
        actor=staff,
    )
    row.refresh_from_db()
    assert row.google_recurring_event_id == "fictional-series"


@pytest.mark.parametrize(
    "kinds", [("clinic", "personal"), ("personal", "clinic"), ("personal", "personal")]
)
def test_concurrent_imports_create_one_physical_event_link(kinds, monkeypatch):
    actors, selections, contacts = [], [], []
    for label in ("first", "second"):
        actor = get_user_model().objects.create_user(username=f"fictional-{label}")
        owner = save_google_connection(
            actor=actor,
            google_subject=f"fictional-{label}",
            account_email=f"{label}@example.invalid",
            refresh_token=f"fictional-{label}",
            scopes="calendar.events",
        )
        actors.append(actor)
        selections.append(
            GoogleCalendarSelection.objects.create(
                connection=owner, google_calendar_id="shared@example.invalid", label="Partilhado"
            )
        )
        contacts.append(
            Contact.objects.create(display_name=f"Pessoa Fictícia {label}", source="MANUAL")
        )
    clinic = Calendar.objects.create(google_calendar_id="shared@example.invalid", label="Clínica")
    provider = FakeCalendar()
    event = provider.create_event(
        calendar_id=clinic.google_calendar_id,
        request_key=uuid.uuid4(),
        draft=EventDraft("Consulta Fictícia", START, START + timedelta(minutes=30)),
    )
    first_read, competitor = threading.Event(), threading.Event()
    read_event = provider.get_event
    reads, read_lock = 0, threading.Lock()

    def get_event(**kwargs):
        nonlocal reads
        with read_lock:
            reads += 1
            first = reads == 1
        if first:
            first_read.set()
            assert competitor.wait(10), "Competing import never reached its event lock/read"
        else:
            # Before the fix, both reads race past the ownership checks.
            competitor.set()
        return read_event(**kwargs)

    monkeypatch.setattr(provider, "get_event", get_event)
    monkeypatch.setattr(providers, "calendar", lambda: provider)
    monkeypatch.setattr(providers, "calendar_for_connection", lambda owner: provider)

    def attempt(index):
        close_old_connections()

        def observe_lock(execute, sql, params, many, context):
            if index == 1 and "pg_advisory_xact_lock" in sql:
                # Signal BEFORE executing a possibly blocked lock. No barrier is held
                # inside the common lock, so the winner can finish and unblock us.
                competitor.set()
            return execute(sql, params, many, context)

        try:
            with connection.execute_wrapper(observe_lock):
                function = (
                    services.import_google_event
                    if kinds[index] == "clinic"
                    else services.import_personal_google_event
                )
                row = function(
                    calendar_id=clinic.id if kinds[index] == "clinic" else selections[index].id,
                    google_event_id=event.event_id,
                    reviewed_etag=event.etag,
                    contact_id=contacts[index].id,
                    actor=actors[index],
                )
                return str(row.id)
        except ConflictError:
            return "conflict"
        finally:
            connection.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(attempt, 0)
        assert first_read.wait(10), "First import never read the provider event"
        second = pool.submit(attempt, 1)
        results = [first.result(timeout=15), second.result(timeout=15)]
    assert results.count("conflict") == 1
    assert Appointment.objects.filter(google_event_id=event.event_id).count() == 1
