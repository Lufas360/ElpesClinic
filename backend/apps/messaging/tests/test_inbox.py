from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from apps.messaging.models import ChannelAccount, ChannelIdentity, Conversation, Message

pytestmark = pytest.mark.django_db
NOW = datetime(2026, 9, 24, 9, 0, tzinfo=UTC)


@pytest.fixture
def accounts():
    return {
        provider: ChannelAccount.objects.create(
            provider=provider, external_account_id=provider.lower(), label=provider.title()
        )
        for provider in ("WHATSAPP", "INSTAGRAM")
    }


def conversation(account, sender, *, at=NOW, unread=0, handle="", contact=None, **extra):
    identity = ChannelIdentity.objects.create(
        channel_account=account,
        external_identity_id=sender,
        display_handle=handle,
        contact=contact,
        link_state="LINKED" if contact else "UNLINKED",
    )
    return Conversation.objects.create(
        channel_identity=identity, last_message_at=at, unread_count=unread, **extra
    )


def message(conversation, *, at=NOW, kind="TEXT", body="Olá", media=None):
    return Message.objects.create(
        conversation=conversation,
        channel_account=conversation.channel_identity.channel_account,
        direction="INBOUND",
        state="RECEIVED",
        kind=kind,
        body=body,
        media=media,
        sent_at=at,
    )


def ids(response):
    return [row["id"] for row in response.json()["results"]]


def test_the_inbox_lists_open_conversations_by_activity_with_a_stable_tie_break(
    staff_client, accounts
):
    whatsapp = accounts["WHATSAPP"]
    older = conversation(whatsapp, "1", at=NOW - timedelta(hours=1))
    tied = sorted(
        [conversation(whatsapp, "2"), conversation(whatsapp, "3")], key=lambda c: c.id, reverse=True
    )
    silent = conversation(whatsapp, "4", at=None)
    conversation(whatsapp, "5", state="ARCHIVED")

    response = staff_client.get("/api/v1/conversations")

    assert response.status_code == 200
    assert ids(response) == [str(c.id) for c in [*tied, older, silent]]


def test_filters_combine_with_and(staff_client, accounts):
    wanted = conversation(accounts["WHATSAPP"], "1", unread=2)
    conversation(accounts["WHATSAPP"], "2")
    conversation(accounts["INSTAGRAM"], "3", unread=1)

    response = staff_client.get(
        "/api/v1/conversations", {"provider": "WHATSAPP", "unread_only": "true"}
    )

    assert ids(response) == [str(wanted.id)]


def test_an_empty_inbox_is_an_empty_page(staff_client):
    response = staff_client.get("/api/v1/conversations", {"state": "ARCHIVED"})

    assert response.status_code == 200
    assert response.json() == {"count": 0, "next": None, "previous": None, "results": []}


def test_rows_show_a_safe_name_and_a_bounded_preview(staff_client, accounts, contact):
    whatsapp = accounts["WHATSAPP"]
    unnamed = conversation(whatsapp, "1", at=NOW - timedelta(hours=2))
    named = conversation(whatsapp, "2", at=NOW - timedelta(hours=1), handle="Rui")
    linked = conversation(whatsapp, "3", handle="Ana WhatsApp", contact=contact)
    message(unnamed, body="x" * 500)
    message(named, kind="UNSUPPORTED", body="")
    message(linked, at=NOW - timedelta(minutes=1), body="primeira")
    message(linked, body="última")

    rows = {row["id"]: row for row in staff_client.get("/api/v1/conversations").json()["results"]}

    assert rows[str(unnamed.id)]["display_name"] == "Contacto sem nome"
    assert rows[str(unnamed.id)]["last_message"]["preview"] == "x" * 120
    assert rows[str(named.id)]["display_name"] == "Rui"
    assert rows[str(named.id)]["last_message"]["preview"] == "Mensagem não suportada"
    assert rows[str(named.id)]["contact"] is None
    assert rows[str(linked.id)]["display_name"] == "Ana Teste"
    assert rows[str(linked.id)]["contact"] == str(contact.id)
    assert rows[str(linked.id)]["last_message"] == {
        "preview": "última",
        "direction": "INBOUND",
        "state": "RECEIVED",
    }


def test_a_conversation_without_messages_has_no_preview(staff_client, accounts):
    conversation(accounts["WHATSAPP"], "1", at=None)

    [row] = staff_client.get("/api/v1/conversations").json()["results"]

    assert (row["last_message"], row["last_message_at"]) == (None, None)


def test_history_is_newest_first_and_never_shows_raw_unsupported_content(staff_client, accounts):
    thread = conversation(accounts["WHATSAPP"], "1")
    first = message(thread, at=NOW - timedelta(minutes=2), body="<script>alert(1)</script>")
    media = message(
        thread,
        at=NOW - timedelta(minutes=1),
        kind="MEDIA",
        body="",
        media={"type": "image", "id": "md1", "mime_type": "image/jpeg"},
    )
    captioned = message(
        thread,
        at=NOW - timedelta(seconds=30),
        kind="MEDIA",
        body="Raio-X",
        media={"type": "image", "id": "md2", "mime_type": "image/jpeg"},
    )
    unsupported = message(thread, kind="UNSUPPORTED", body="raw")

    response = staff_client.get(f"/api/v1/conversations/{thread.id}/messages")

    rows = response.json()["results"]
    assert [row["id"] for row in rows] == [
        str(m.id) for m in (unsupported, captioned, media, first)
    ]
    assert rows[0]["body"] == "Mensagem não suportada"
    assert (rows[1]["body"], rows[1]["media_type"]) == ("Raio-X", "image")
    assert (rows[2]["body"], rows[2]["media_type"]) == ("Multimédia", "image")
    assert "md1" not in response.content.decode()
    assert rows[3]["body"] == "<script>alert(1)</script>"  # inert data; the UI escapes it


def test_history_of_an_unknown_conversation_is_404(staff_client):
    response = staff_client.get(
        "/api/v1/conversations/00000000-0000-4000-8000-000000000000/messages"
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_history_pages_are_bounded(staff_client, accounts):
    thread = conversation(accounts["WHATSAPP"], "1")
    for minute in range(3):
        message(thread, at=NOW - timedelta(minutes=minute))

    page = staff_client.get(f"/api/v1/conversations/{thread.id}/messages", {"page_size": 2}).json()

    assert (page["count"], len(page["results"]), page["next"] is not None) == (3, 2, True)
    assert (
        staff_client.get(f"/api/v1/conversations/{thread.id}/messages", {"page": 9}).status_code
        == 404
    )


@pytest.fixture
def same_second_messages(accounts):
    thread = conversation(accounts["WHATSAPP"], "fictional-same-second")
    rows = []
    for identifier, body, created_at in (
        (2, "Primeira mensagem fictícia", NOW),
        (1, "Segunda mensagem fictícia", NOW + timedelta(milliseconds=1)),
    ):
        row = Message.objects.create(
            id=UUID(int=identifier),
            conversation=thread,
            channel_account=thread.channel_identity.channel_account,
            direction="INBOUND",
            state="RECEIVED",
            body=body,
            sent_at=NOW,
        )
        Message.objects.filter(pk=row.pk).update(created_at=created_at)
        rows.append(row)
    return thread, rows


def test_same_second_history_pages_follow_local_creation_order(staff_client, same_second_messages):
    thread, (older, newer) = same_second_messages
    path = f"/api/v1/conversations/{thread.id}/messages"

    first = staff_client.get(path, {"page_size": 1})
    second = staff_client.get(path, {"page_size": 1, "page": 2})

    assert ids(first) == [str(newer.id)]
    assert ids(second) == [str(older.id)]


def test_same_second_preview_matches_the_newest_stored_message(staff_client, same_second_messages):
    thread, (_, newer) = same_second_messages

    [row] = staff_client.get("/api/v1/conversations").json()["results"]

    assert row["id"] == str(thread.id)
    assert row["last_message"]["preview"] == newer.body


def test_equal_creation_times_keep_a_stable_history_tie_break(staff_client, same_second_messages):
    thread, rows = same_second_messages
    Message.objects.filter(conversation=thread).update(created_at=NOW)
    path = f"/api/v1/conversations/{thread.id}/messages"

    response = staff_client.get(path)

    expected = sorted(rows, key=lambda row: row.id, reverse=True)
    assert ids(response) == [str(row.id) for row in expected]


def test_opening_a_conversation_clears_unread_and_the_badge(staff_client, accounts):
    thread = conversation(accounts["WHATSAPP"], "1", unread=3, unread_revision=4)
    conversation(accounts["WHATSAPP"], "2", unread=1)
    conversation(accounts["WHATSAPP"], "3", unread=4, state="ARCHIVED")
    message(thread, body="Pode ser amanhã?")
    assert staff_client.get("/api/v1/conversations/unread").json() == {"conversations": 2}

    response = staff_client.post(
        f"/api/v1/conversations/{thread.id}/read",
        {"unread_revision": 4},
        content_type="application/json",
    )
    again = staff_client.post(
        f"/api/v1/conversations/{thread.id}/read",
        {"unread_revision": 4},
        content_type="application/json",
    )

    assert (response.status_code, again.status_code) == (200, 200)
    assert response.json()["unread_count"] == again.json()["unread_count"] == 0
    assert response.json()["unread_revision"] == again.json()["unread_revision"] == 4
    assert response.json()["last_message"]["preview"] == "Pode ser amanhã?"
    assert staff_client.get("/api/v1/conversations/unread").json() == {"conversations": 1}


@pytest.mark.parametrize("revision", [None, -1, "not-a-revision"])
def test_marking_read_requires_a_nonnegative_observed_revision(staff_client, accounts, revision):
    thread = conversation(accounts["WHATSAPP"], "1", unread=2, unread_revision=3)
    body = {} if revision is None else {"unread_revision": revision}

    response = staff_client.post(
        f"/api/v1/conversations/{thread.id}/read", body, content_type="application/json"
    )

    thread.refresh_from_db()
    assert response.status_code == 400
    assert (thread.unread_count, thread.unread_revision) == (2, 3)


def test_a_stale_read_acknowledgement_preserves_new_unread_messages(staff_client, accounts):
    thread = conversation(accounts["WHATSAPP"], "1", unread=3, unread_revision=8)

    response = staff_client.post(
        f"/api/v1/conversations/{thread.id}/read",
        {"unread_revision": 7},
        content_type="application/json",
    )

    thread.refresh_from_db()
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"
    assert (thread.unread_count, thread.unread_revision) == (3, 8)


def test_inbox_reads_require_sign_in(client, accounts):
    thread = conversation(accounts["WHATSAPP"], "1")

    for path in (
        "/api/v1/conversations",
        "/api/v1/conversations/unread",
        f"/api/v1/conversations/{thread.id}/messages",
    ):
        assert client.get(path).status_code == 401
    assert (
        client.post(
            f"/api/v1/conversations/{thread.id}/read",
            {"unread_revision": thread.unread_revision},
            content_type="application/json",
        ).status_code
        == 401
    )
