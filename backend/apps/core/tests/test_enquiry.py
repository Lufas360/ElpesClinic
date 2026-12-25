"""A fictional enquiry, from the first message to the outcome of the appointment (TEE-34, case 12).
It goes through the API and the task worker, like the app, and after every step all pages have to
tell the same story about that person."""

import hashlib
import hmac
import json
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import time_machine
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client

from apps.integrations import providers
from apps.integrations.calendar import FakeCalendar
from apps.integrations.google_calendar import CalendarAuthorizationRequired
from apps.integrations.meta import FakeMessaging
from apps.journey.models import ClinicService
from apps.messaging.models import ChannelAccount
from apps.scheduling.models import Calendar

SECRET = "fictional-test-secret"
SEPTEMBER = "start=2026-09-01T00:00:00Z&end=2026-10-01T00:00:00Z"
PAGES = {
    "contacts": "contacts",
    "board": "journey/board",
    "inbox": "conversations",
    "unread": "conversations/unread",
    "attention": "messaging/attention",
    "tasks": "follow-ups",
    "agenda": f"appointments?{SEPTEMBER}",
    "google": f"appointments/reconciliation?{SEPTEMBER}",
    "campaigns": "campaigns/summary?start=2026-09-01&end=2026-09-30",
}


@pytest.fixture
def clock():
    with time_machine.travel(datetime(2026, 9, 24, 9, 0, tzinfo=UTC), tick=False) as clock:
        yield clock


@pytest.fixture
def clinic(settings, monkeypatch):
    """The clinic's accounts at Meta and Google. Neither is real."""
    settings.META_APP_SECRET = SECRET
    settings.MESSAGING_MOCK_WHATSAPP_TEMPLATES = {
        "fictional-phone": {
            "fictional_booking": {
                "language": "pt_PT",
                "parameter_count": 2,
                "simulated_approval": True,
                "notification_kind": "CONFIRMATION",
            }
        }
    }
    whatsapp, google = FakeMessaging(), FakeCalendar()
    monkeypatch.setattr(providers, "messaging", lambda provider=None: whatsapp)
    monkeypatch.setattr(providers, "calendar", lambda: google)
    ChannelAccount.objects.create(provider="WHATSAPP", external_account_id="fictional-phone")
    calendar = Calendar.objects.create(google_calendar_id="fictional-calendar", label="Clínica")
    service = ClinicService.objects.create(code="avaliacao", label="Consulta de avaliação")
    return SimpleNamespace(
        whatsapp=whatsapp, google=google, calendar=str(calendar.id), service=str(service.id)
    )


def call(client, path, body=None, *, expect=200):
    url = f"/api/v1/{path}"
    kind = {"content_type": "application/json"}
    response = client.get(url) if body is None else client.post(url, body, **kind)
    assert response.status_code == expect, (path, response.content.decode())
    return response.json()


def write_to_clinic(text, *, message_id, at, delivery=1):
    """Meta delivers a message of the person who enquires, and the worker takes it in."""
    message = {
        "from": "351900000001",
        "id": message_id,
        "timestamp": str(int(at.timestamp())),
        "type": "text",
        "text": {"body": text},
    }
    value = {
        "messaging_product": "whatsapp",
        "metadata": {"phone_number_id": "fictional-phone"},
        "contacts": [{"wa_id": "351900000001", "profile": {"name": "Rita"}}],
        "messages": [message],
    }
    entry = {"id": "fictional-waba", "changes": [{"field": "messages", "value": value}]}
    body = json.dumps(
        {"object": "whatsapp_business_account", "entry": [entry], "fictional_delivery": delivery}
    ).encode()
    signature = "sha256=" + hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()
    response = Client().post(
        "/api/v1/webhooks/meta/whatsapp",
        body,
        content_type="application/json",
        HTTP_X_HUB_SIGNATURE_256=signature,
    )
    assert response.status_code == 200
    work()


def work():
    call_command("db_worker", batch=True, reload=False, startup_delay=False, verbosity=0)


def agreed(*answers):
    assert all(answer == answers[0] for answer in answers), answers
    return answers[0]


def each(field, *rows):
    return [row[field] for row in rows]


def everywhere(client):
    """Reads every page and the contact's record. Returns what they say, when they all agree."""
    page = {name: call(client, path) for name, path in PAGES.items()}
    [listed], [card], [chat] = page["contacts"]["results"], page["board"], page["inbox"]["results"]
    [numbers], tasks, booked = page["campaigns"], page["tasks"]["results"], page["agenda"]
    record = call(client, f"contacts/{listed['id']}/record")
    person, [their_chat], theirs = (
        record["contact"],
        record["conversations"],
        record["appointments"],
    )
    assert call(client, f"follow-ups?contact={person['id']}")["results"] == tasks
    assert page["unread"]["conversations"] == (chat["unread_count"] > 0)
    compared = [
        {**row, **{field: row[f"appointment_{field}"] for field in ("id", "state", "version")}}
        for row in page["google"]["items"]
    ]
    facts = ("id", "state", "version", "sync_state", "starts_at", "ends_at")
    names = each("contact_name", card, chat, their_chat, *booked, *compared, *tasks)
    sources = each("contact_source", card, *booked)
    return SimpleNamespace(
        contact=agreed(listed["id"], person["id"], *each("contact", card, chat, *booked, *tasks)),
        name=agreed(listed["display_name"], person["display_name"], *names),
        source=agreed(numbers["source"], listed["source"], person["source"], *sources),
        stage=agreed(*each("stage", listed, card, record["card"]), *each("contact_stage", *booked)),
        last_activity=agreed(*each("last_activity_at", listed, card, person)),
        chat=agreed(chat["id"], their_chat["id"], card["conversation"]),
        waiting_on=agreed(*each("waiting_on", chat, their_chat)),
        owner=agreed(*each("assigned_to", chat, their_chat)),
        unread=agreed(*each("unread_count", chat, their_chat)),
        bookings=agreed(
            *([each(fact, *rows) for fact in facts] for rows in (booked, theirs, compared))
        ),
        numbers=[numbers["leads"], numbers["booked"], numbers["attended"]],
        tasks=each("title", *tasks),
        attention=page["attention"]["count"],
    )


@pytest.mark.django_db(transaction=True)
def test_an_enquiry_is_the_same_story_on_every_page(
    clinic, clock, staff, staff_client, monkeypatch
):
    colleague = Client()
    colleague.force_login(get_user_model().objects.create_user(username="colega"))

    # Somebody writes. Meta delivers it twice, and then once more in another request.
    for delivery in (1, 1, 2):
        write_to_clinic(
            "Olá, gostava de marcar.",
            message_id="wamid.fictional-1",
            at=datetime.now(UTC),
            delivery=delivery,
        )
    [chat] = call(staff_client, "conversations")["results"]
    assert (chat["contact"], chat["unread_count"]) == (None, 1)
    assert call(staff_client, "contacts")["results"] == call(staff_client, "journey/board") == []

    # Staff add the person from the conversation. A colleague was about to do the same.
    person = {"version": chat["identity_version"], "display_name": "Rita Fictícia"}
    call(staff_client, f"channel-identities/{chat['channel_identity']}/contact", person, expect=201)
    call(colleague, f"channel-identities/{chat['channel_identity']}/contact", person, expect=409)
    now = everywhere(staff_client)
    assert (now.name, now.source, now.stage) == ("Rita Fictícia", "WHATSAPP", "NOVO_CONTACTO")
    assert (now.unread, now.waiting_on, now.numbers) == (1, "CLINIC", [1, 0, 0])

    # One of them takes the conversation and answers. The answer is sent once.
    clock.move_to(datetime(2026, 9, 24, 9, 5, tzinfo=UTC))
    inbox = f"conversations/{chat['id']}"
    mine = {"assignment_version": chat["assignment_version"]}
    call(staff_client, f"{inbox}/claim", mine)
    call(colleague, f"{inbox}/claim", mine, expect=409)
    call(staff_client, f"{inbox}/read", {"unread_revision": chat["unread_revision"]})
    answer = {"body": "Bom dia! Sexta às 10h?", "client_request_key": str(uuid.uuid4())}
    sent = [call(staff_client, f"{inbox}/messages", answer, expect=201)["id"] for _ in range(2)]
    assert sent[0] == sent[1] and len(clinic.whatsapp.outbox) == 1
    now = everywhere(staff_client)
    assert (now.unread, now.waiting_on, now.owner) == (0, "CONTACT", str(staff.id))
    assert now.last_activity == "2026-09-24T10:05:00+01:00"

    # The card moves. A page from before that can't move it.
    [card] = call(staff_client, "journey/board")
    move = {"version": card["version"], "to_stage": "ACOMPANHAMENTO"}
    call(staff_client, f"journey/cards/{card['id']}/move", move)
    call(
        colleague, f"journey/cards/{card['id']}/move", {**move, "to_stage": "PENDENCIA"}, expect=409
    )
    assert everywhere(staff_client).stage == "ACOMPANHAMENTO"

    # Google has withdrawn the clinic's access, so nothing is booked, and every page shows that.
    booking = {
        "contact": now.contact,
        "calendar": clinic.calendar,
        "service": clinic.service,
        "starts_at": "2026-09-25T10:00:00+01:00",
        "ends_at": "2026-09-25T10:45:00+01:00",
        "client_request_key": str(uuid.uuid4()),
    }
    with monkeypatch.context() as withdrawn:
        withdrawn.setattr(
            clinic.google, "find_event", Mock(side_effect=CalendarAuthorizationRequired)
        )
        refused = call(staff_client, "appointments", booking, expect=400)
    assert refused["error"]["code"] == "calendar_authorization_required"
    task = {
        "title": "Voltar a marcar",
        "due_at": "2026-09-24T17:00:00+01:00",
        "waiting_on": "CLINIC",
    }
    task |= {"contact": now.contact, "owner": str(staff.id)}
    task = call(staff_client, "follow-ups", task, expect=201)
    now = everywhere(staff_client)
    assert (now.stage, now.numbers, now.tasks) == ("ACOMPANHAMENTO", [1, 0, 0], ["Voltar a marcar"])
    assert now.bookings[1:4] == [["CONFIRMED"], [1], ["FAILED"]]

    # With access again, the same request is taken up. Sent twice, it is still one appointment.
    clock.move_to(datetime(2026, 9, 24, 9, 10, tzinfo=UTC))
    booked = [call(staff_client, "appointments", booking, expect=201)["id"] for _ in range(2)]
    assert len(clinic.google.events["fictional-calendar"]) == 1
    work()
    call(staff_client, f"follow-ups/{task['id']}/complete", {"version": task["version"]})
    now = everywhere(staff_client)
    assert (now.stage, now.numbers) == ("PRIMEIRA_CONSULTA_MARCADA", [1, 1, 0])
    assert now.bookings[:4] == [[booked[0]], ["CONFIRMED"], [1], ["SYNCED"]]
    assert booked[0] == booked[1]
    assert (now.tasks, now.attention) == ([], 0)
    messages = call(staff_client, f"{inbox}/messages")["results"]
    assert len(clinic.whatsapp.outbox) == len(messages) - 1 == 2
    assert messages[0]["body"] == "Confirmação da marcação: 25/09/2026 às 10:00."

    # The person answers the next day, on the way.
    clock.move_to(datetime(2026, 9, 25, 8, 30, tzinfo=UTC))
    write_to_clinic("Até já!", message_id="wamid.fictional-2", at=datetime.now(UTC))
    now = everywhere(staff_client)
    assert (now.unread, now.waiting_on, now.owner) == (1, "CLINIC", str(staff.id))
    assert now.last_activity == "2026-09-25T09:30:00+01:00"

    # They came. That is recorded once, and a colleague's old page can't turn it around.
    clock.move_to(datetime(2026, 9, 25, 9, 50, tzinfo=UTC))
    outcome = {"version": 1, "attended": True}
    for _ in range(2):
        call(staff_client, f"appointments/{booked[0]}/attendance", outcome)
    missed = {"version": 1, "attended": False}
    call(colleague, f"appointments/{booked[0]}/attendance", missed, expect=409)
    now = everywhere(staff_client)
    assert (now.stage, now.numbers) == ("REALIZADA", [1, 1, 1])
    assert now.bookings[:4] == [[booked[0]], ["ATTENDED"], [2], ["SYNCED"]]
    [card] = call(staff_client, "journey/board")
    history = call(staff_client, f"journey/cards/{card['id']}/history")
    assert [step["to_stage"] for step in history] == [
        "REALIZADA",
        "PRIMEIRA_CONSULTA_MARCADA",
        "ACOMPANHAMENTO",
        "NOVO_CONTACTO",
    ]

    # Whoever may no longer sign in sees nothing of this on any page.
    get_user_model().objects.filter(username="colega").update(is_active=False)
    for client in (Client(), colleague):
        for path in (*PAGES.values(), f"contacts/{now.contact}/record", f"{inbox}/messages"):
            assert call(client, path, expect=401)["error"]["code"] == "not_authenticated"
