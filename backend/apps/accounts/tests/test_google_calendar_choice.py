from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from django.contrib.auth import get_user_model
from django.db import connections

from apps.accounts.models import GoogleCalendarSelection
from apps.accounts.services import save_google_connection, select_google_calendars
from apps.integrations import providers


@pytest.fixture
def connection(staff, settings):
    settings.INTEGRATIONS = "live"
    return save_google_connection(
        actor=staff,
        google_subject="fictional-sub",
        account_email="staff@example.invalid",
        refresh_token="fictional-refresh",
        scopes="calendar.events calendar.calendarlist.readonly",
    )


@pytest.mark.django_db
def test_staff_can_choose_accessible_calendar_and_selection_survives_new_session(
    staff, staff_client, connection, monkeypatch
):
    class Provider:
        def list_calendars(self):
            return [
                {
                    "id": "personal@example.invalid",
                    "summary": "Pessoal",
                    "timeZone": "Europe/Lisbon",
                    "accessRole": "owner",
                },
                {
                    "id": "private@example.invalid",
                    "summary": "Sem acesso",
                    "accessRole": "freeBusyReader",
                },
            ]

    monkeypatch.setattr(providers, "calendar_for_connection", lambda row: Provider())
    response = staff_client.get("/api/v1/google-calendar/calendars")
    assert response.status_code == 200
    assert [row["id"] for row in response.json()["calendars"]] == ["personal@example.invalid"]
    saved = staff_client.put(
        "/api/v1/google-calendar/calendars/selection",
        {"calendar_ids": ["personal@example.invalid"]},
        content_type="application/json",
    )
    assert saved.status_code == 200
    assert saved.json()["calendars"][0]["selected"] is True
    assert (
        GoogleCalendarSelection.objects.get(connection=connection).google_calendar_id
        == "personal@example.invalid"
    )
    staff_client.logout()
    staff_client.force_login(staff)
    assert (
        staff_client.get("/api/v1/google-calendar/calendars").json()["calendars"][0]["selected"]
        is True
    )


@pytest.mark.django_db
def test_unknown_or_unreadable_calendar_is_rejected_without_changing_selection(
    staff_client, connection, monkeypatch
):
    class Provider:
        def list_calendars(self):
            return [
                {"id": "readable@example.invalid", "summary": "Legível", "accessRole": "reader"}
            ]

    monkeypatch.setattr(providers, "calendar_for_connection", lambda row: Provider())
    for identifier in ("unknown@example.invalid", "private@example.invalid"):
        response = staff_client.put(
            "/api/v1/google-calendar/calendars/selection",
            {"calendar_ids": [identifier]},
            content_type="application/json",
        )
        assert response.status_code == 400
    assert not GoogleCalendarSelection.objects.exists()


@pytest.mark.django_db
def test_selection_and_available_calendars_are_staff_private(
    staff, staff_client, connection, monkeypatch
):
    class Provider:
        def list_calendars(self):
            return [{"id": "personal@example.invalid", "summary": "Pessoal", "accessRole": "owner"}]

    monkeypatch.setattr(providers, "calendar_for_connection", lambda row: Provider())
    staff_client.put(
        "/api/v1/google-calendar/calendars/selection",
        {"calendar_ids": ["personal@example.invalid"]},
        content_type="application/json",
    )
    other = get_user_model().objects.create_user(username="fictional-other")
    staff_client.force_login(other)
    response = staff_client.get("/api/v1/google-calendar/calendars")
    assert response.status_code == 400
    assert "personal@example.invalid" not in response.content.decode()
    assert GoogleCalendarSelection.objects.filter(connection__user=staff).count() == 1


@pytest.mark.django_db
def test_lost_calendar_access_is_reported_instead_of_silently_kept(
    staff_client, connection, monkeypatch
):
    GoogleCalendarSelection.objects.create(
        connection=connection, google_calendar_id="lost@example.invalid", label="Perdido"
    )

    class Provider:
        def list_calendars(self):
            return [{"id": "other@example.invalid", "summary": "Outro", "accessRole": "reader"}]

    monkeypatch.setattr(providers, "calendar_for_connection", lambda row: Provider())
    response = staff_client.get("/api/v1/google-calendar/calendars")
    assert response.status_code == 200
    lost = next(
        item for item in response.json()["calendars"] if item["id"] == "lost@example.invalid"
    )
    assert lost["selected"] is True
    assert lost["accessible"] is False
    saved = staff_client.put(
        "/api/v1/google-calendar/calendars/selection",
        {"calendar_ids": ["other@example.invalid"]},
        content_type="application/json",
    )
    assert saved.status_code == 200
    assert list(GoogleCalendarSelection.objects.values_list("google_calendar_id", flat=True)) == [
        "other@example.invalid"
    ]


@pytest.mark.django_db
def test_reconnecting_different_google_account_clears_prior_calendar_choices(staff, connection):
    GoogleCalendarSelection.objects.create(
        connection=connection, google_calendar_id="shared@example.invalid", label="Partilhado"
    )
    save_google_connection(
        actor=staff,
        google_subject="different-fictional-sub",
        account_email="other@example.invalid",
        refresh_token="different-fictional-refresh",
        scopes="calendar.events calendar.calendarlist.readonly",
    )
    assert not GoogleCalendarSelection.objects.filter(connection=connection).exists()


@pytest.mark.django_db(transaction=True)
def test_account_switch_cannot_keep_selection_validated_under_old_grant(
    staff, connection, monkeypatch
):
    entered_provider = Event()
    release_provider = Event()
    switch_started = Event()
    switch_finished = Event()

    class Provider:
        def list_calendars(self):
            entered_provider.set()
            assert release_provider.wait(timeout=5)
            return [{"id": "old@example.invalid", "summary": "Antigo", "accessRole": "owner"}]

    monkeypatch.setattr(providers, "calendar_for_connection", lambda row: Provider())

    def switch_account():
        switch_started.set()
        try:
            return save_google_connection(
                actor=staff,
                google_subject="new-fictional-sub",
                account_email="new@example.invalid",
                refresh_token="new-fictional-refresh",
                scopes="calendar.events calendar.calendarlist.readonly",
            )
        finally:
            switch_finished.set()
            connections.close_all()

    def choose_calendar():
        try:
            return select_google_calendars(user=staff, calendar_ids=["old@example.invalid"])
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        selection = pool.submit(choose_calendar)
        assert entered_provider.wait(timeout=5)
        switched = pool.submit(switch_account)
        assert switch_started.wait(timeout=5)
        # The selection holds the connection lock throughout remote validation.
        assert not switch_finished.wait(timeout=0.5)
        release_provider.set()
        selection.result(timeout=5)
        switched.result(timeout=5)
    connection.refresh_from_db()
    assert connection.google_subject == "new-fictional-sub"
    assert not GoogleCalendarSelection.objects.filter(connection=connection).exists()
