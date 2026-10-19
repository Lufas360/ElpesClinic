"""Connected agenda recovery accepts a row ID/version, never a browser-held payload."""

import uuid

import pytest
from django.contrib.auth import get_user_model

from apps.contacts.models import Contact
from apps.integrations import providers
from apps.integrations.calendar import FakeCalendar
from apps.integrations.errors import ProviderUnavailable
from apps.scheduling.models import Appointment, Calendar

pytestmark = pytest.mark.django_db


@pytest.fixture
def retry_provider(monkeypatch):
    fake = FakeCalendar()
    monkeypatch.setattr(providers, "calendar", lambda: fake)
    return fake


@pytest.fixture
def retry_body(contact):
    calendar = Calendar.objects.create(google_calendar_id="ui-retry-test", label="Clínica Teste")
    return {
        "contact": str(contact.id),
        "calendar": str(calendar.id),
        "starts_at": "2026-09-25T09:00:00Z",
        "ends_at": "2026-09-25T09:30:00Z",
        "client_request_key": str(uuid.uuid4()),
    }


def post(client, path, body):
    return client.post(f"/api/v1/appointments{path}", body, content_type="application/json")


def retry(client, row, version=None):
    return post(
        client, f"/{row.id}/retry", {"version": row.version if version is None else version}
    )


@pytest.mark.parametrize("inline", [False, True])
def test_retry_failed_booking_preserves_original_contact_mode_and_request(
    staff_client, staff, retry_body, retry_provider, monkeypatch, inline
):
    if inline:
        retry_body.pop("contact")
        retry_body["contact_name"] = "Contacto Recuperação Teste"
    create = retry_provider.create_event

    def create_then_timeout(**kwargs):
        create(**kwargs)
        raise ProviderUnavailable("timeout")

    monkeypatch.setattr(retry_provider, "create_event", create_then_timeout)
    assert post(staff_client, "", retry_body).status_code in (202, 400, 502, 503)
    row = Appointment.objects.get()
    assert not row.google_event_id and row.history.count() == 0
    contact_id = row.contact_id
    contact_name = row.contact.display_name
    contacts_before = Contact.objects.count()
    remote_revision = retry_provider.revision
    monkeypatch.setattr(retry_provider, "create_event", create)
    staff_client.force_login(get_user_model().objects.create_user(username="other-booking-test"))
    assert retry(staff_client, row).status_code == 409
    row.refresh_from_db()
    assert not row.google_event_id and row.history.count() == 0
    staff_client.force_login(staff)
    response = retry(staff_client, row)
    assert response.status_code == 200
    row.refresh_from_db()
    assert response.json()["id"] == str(row.id) and row.sync_state == "SYNCED"
    assert row.contact_id == contact_id and Contact.objects.count() == contacts_before
    assert Appointment.objects.count() == row.history.count() == 1
    assert len(retry_provider.events["ui-retry-test"]) == 1
    assert retry_provider.revision == remote_revision
    assert row.contact.display_name == (retry_body["contact_name"] if inline else contact_name)
    assert retry(staff_client, row).status_code == 200
    assert row.history.count() == 1 and retry_provider.revision == remote_revision


@pytest.mark.parametrize("action", ["reschedule", "cancel"])
def test_retry_pending_change_uses_durable_intent_and_original_change_actor(
    staff_client, staff, retry_body, retry_provider, monkeypatch, action
):
    assert post(staff_client, "", retry_body).status_code == 201
    row = Appointment.objects.get()
    # A colleague may initiate a change; only that colleague may resume it.
    changer = get_user_model().objects.create_user(username="change-author-test")
    staff_client.force_login(changer)
    method = "update_event" if action == "reschedule" else "cancel_event"
    write = getattr(retry_provider, method)
    writes = []

    def write_then_timeout(**kwargs):
        writes.append(kwargs)
        write(**kwargs)
        raise ProviderUnavailable("timeout")

    monkeypatch.setattr(retry_provider, method, write_then_timeout)
    body = {"version": row.version}
    if action == "reschedule":
        body.update(starts_at="2026-09-26T10:00:00Z", ends_at="2026-09-26T10:30:00Z")
    else:
        body["reason"] = "Indisponibilidade de teste"
    assert post(staff_client, f"/{row.id}/{action}", body).status_code in (202, 400, 502, 503)
    row.refresh_from_db()
    assert row.pending_change and row.version == 1 and row.history.count() == 1
    original_intent = row.pending_change.copy()
    remote_revision = retry_provider.revision
    # A fresh agenda read exposes recovery availability without leaking its payload.
    listing = staff_client.get(
        "/api/v1/appointments",
        {"start": "2026-09-01T00:00:00Z", "end": "2026-10-01T00:00:00Z"},
    )
    assert listing.status_code == 200
    exposed = listing.json()[0]
    assert exposed["has_pending_change"] is True
    assert "pending_change" not in exposed
    assert "reason" not in exposed and "actor" not in exposed
    staff_client.force_login(staff)
    assert retry(staff_client, row).status_code == 409
    row.refresh_from_db()
    assert row.pending_change == original_intent and row.history.count() == 1
    staff_client.force_login(changer)
    assert retry(staff_client, row, version=row.version + 1).status_code == 409
    response = retry(staff_client, row)
    assert response.status_code == 200
    row.refresh_from_db()
    assert row.version == 2 and row.sync_state == "SYNCED" and row.pending_change is None
    assert response.json()["has_pending_change"] is False
    assert row.history.count() == 2 and len(writes) == 1
    assert retry_provider.revision == remote_revision
    history = row.history.get(appointment_version=2)
    assert history.actor_id == changer.id
    if action == "reschedule":
        assert row.starts_at.isoformat() == "2026-09-26T10:00:00+00:00"
        assert row.ends_at.isoformat() == "2026-09-26T10:30:00+00:00"
    else:
        assert row.state == "CANCELLED" and history.reason == body["reason"]
    assert retry(staff_client, row).status_code == 200
    assert row.history.count() == 2 and retry_provider.revision == remote_revision


def test_retry_synced_row_is_unchanged_but_stale_version_is_conflict(
    staff_client, retry_body, retry_provider
):
    assert post(staff_client, "", retry_body).status_code == 201
    row = Appointment.objects.get()
    before = (row.version, row.starts_at, row.ends_at, row.state, row.google_etag)
    remote_revision = retry_provider.revision
    response = retry(staff_client, row)
    assert response.status_code == 200
    assert response.json()["has_pending_change"] is False
    row.refresh_from_db()
    assert (row.version, row.starts_at, row.ends_at, row.state, row.google_etag) == before
    assert retry(staff_client, row, version=row.version + 1).status_code == 409
    assert row.history.count() == 1 and retry_provider.revision == remote_revision


def test_retry_requires_staff_and_a_current_version(staff_client, retry_body, retry_provider):
    assert post(staff_client, "", retry_body).status_code == 201
    row = Appointment.objects.get()
    for body in ({}, {"version": "invalid"}):
        response = post(staff_client, f"/{row.id}/retry", body)
        assert response.status_code == 400 and "version" in response.json()["error"]["details"]
    staff_client.logout()
    assert retry(staff_client, row).status_code == 401
    assert row.history.count() == 1
