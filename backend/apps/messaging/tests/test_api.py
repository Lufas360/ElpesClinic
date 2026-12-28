import threading
import uuid
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.db import connections
from django.http import Http404
from django.test import Client
from django.utils import timezone

from apps.accounts.models import GoogleCalendarConnection
from apps.core.errors import DomainError
from apps.core.models import AuditEvent
from apps.messaging.models import ChannelAccount, ChannelIdentity, Conversation, Message
from apps.scheduling.models import Appointment, Calendar
from apps.scheduling.selectors import get_appointment

pytestmark = pytest.mark.django_db


@pytest.fixture
def thread(contact):
    account = ChannelAccount.objects.create(
        provider="WHATSAPP", external_account_id="1", label="Receção"
    )
    identity = ChannelIdentity.objects.create(
        channel_account=account,
        external_identity_id="351910000001",
        contact=contact,
        link_state="LINKED",
    )
    conversation = Conversation.objects.create(channel_identity=identity)
    message = Message.objects.create(
        conversation=conversation, channel_account=account, direction="INBOUND", state="RECEIVED"
    )
    return {"identity": identity, "conversation": conversation, "message": message}


def test_inbox_requires_sign_in(client):
    assert client.get("/api/v1/conversations").status_code == 401


def test_inbox_identity_metadata_supports_versioned_linking_without_losing_history(
    staff_client, thread, contact
):
    identity = thread["identity"]
    ChannelIdentity.objects.filter(id=identity.id).update(contact=None, link_state="UNLINKED")
    [row] = staff_client.get("/api/v1/conversations").json()["results"]
    assert row["channel_identity"] == str(identity.id)
    assert row["identity_version"] == identity.version
    assert row["contact"] is None
    link = staff_client.post(
        f"/api/v1/channel-identities/{row['channel_identity']}/link",
        {"contact": str(contact.id), "version": row["identity_version"]},
        content_type="application/json",
    )
    assert link.status_code == 200
    [linked] = staff_client.get("/api/v1/conversations").json()["results"]
    assert linked["identity_version"] == row["identity_version"] + 1
    assert linked["display_name"] == contact.display_name
    unlink_url = f"/api/v1/channel-identities/{linked['channel_identity']}/unlink"
    stale = staff_client.post(
        unlink_url, {"version": row["identity_version"]}, content_type="application/json"
    )
    assert stale.status_code == 409
    unlinked = staff_client.post(
        unlink_url, {"version": linked["identity_version"]}, content_type="application/json"
    )
    assert unlinked.status_code == 200
    [current] = staff_client.get("/api/v1/conversations").json()["results"]
    assert (current["channel_identity"], current["identity_version"], current["contact"]) == (
        str(identity.id),
        linked["identity_version"] + 1,
        None,
    )
    history = staff_client.get(f"/api/v1/conversations/{row['id']}/messages").json()
    assert [message["id"] for message in history["results"]] == [str(thread["message"].id)]


def test_assignment_commands_require_sign_in(client, thread):
    for command in ("claim", "release"):
        response = client.post(
            f"/api/v1/conversations/{thread['conversation'].id}/{command}",
            {"assignment_version": 1},
            content_type="application/json",
        )

        assert response.status_code == 401


def test_staff_claims_an_unassigned_conversation_idempotently_and_the_change_is_audited(
    staff_client, staff, thread
):
    url = f"/api/v1/conversations/{thread['conversation'].id}/claim"

    claimed = staff_client.post(url, {"assignment_version": 1}, content_type="application/json")

    assert claimed.status_code == 200
    assert claimed.json()["assigned_to"] == str(staff.id)
    assert claimed.json()["assignment_version"] == 2
    repeated = staff_client.post(url, {"assignment_version": 2}, content_type="application/json")
    assert repeated.status_code == 200
    assert repeated.json()["assignment_version"] == 2
    assert (
        AuditEvent.objects.filter(
            actor=staff,
            action="UPDATE",
            entity_type="messaging.conversation",
            entity_id=thread["conversation"].id,
            changes={"assigned_to": [None, str(staff.id)]},
        ).count()
        == 1
    )


def test_staff_releases_its_own_conversation_and_the_change_is_audited(staff_client, staff, thread):
    claim_url = f"/api/v1/conversations/{thread['conversation'].id}/claim"
    release_url = f"/api/v1/conversations/{thread['conversation'].id}/release"
    staff_client.post(claim_url, {"assignment_version": 1}, content_type="application/json")

    released = staff_client.post(
        release_url, {"assignment_version": 2}, content_type="application/json"
    )

    assert released.status_code == 200
    assert released.json()["assigned_to"] is None
    assert released.json()["assignment_version"] == 3
    assert (
        AuditEvent.objects.filter(
            actor=staff,
            action="UPDATE",
            entity_type="messaging.conversation",
            entity_id=thread["conversation"].id,
            changes={"assigned_to": [str(staff.id), None]},
        ).count()
        == 1
    )


def test_another_staff_member_cannot_claim_or_release_a_claimed_conversation(
    staff_client, staff, thread
):
    staff_client.post(
        f"/api/v1/conversations/{thread['conversation'].id}/claim",
        {"assignment_version": 1},
        content_type="application/json",
    )
    other = get_user_model().objects.create_user(username="outra-rececao")
    other_client = Client()
    other_client.force_login(other)

    claimed = other_client.post(
        f"/api/v1/conversations/{thread['conversation'].id}/claim",
        {"assignment_version": 2},
        content_type="application/json",
    )
    released = other_client.post(
        f"/api/v1/conversations/{thread['conversation'].id}/release",
        {"assignment_version": 2},
        content_type="application/json",
    )

    assert claimed.status_code == 409
    assert claimed.json()["error"]["code"] == "conflict"
    assert released.status_code == 403
    assert released.json()["error"]["code"] == "permission_denied"
    thread["conversation"].refresh_from_db()
    assert thread["conversation"].assigned_to_id == staff.id


def test_a_stale_release_cannot_clear_a_newer_staff_assignment(staff_client, staff, thread):
    claim_url = f"/api/v1/conversations/{thread['conversation'].id}/claim"
    release_url = f"/api/v1/conversations/{thread['conversation'].id}/release"
    staff_client.post(claim_url, {"assignment_version": 1}, content_type="application/json")
    released = staff_client.post(
        release_url, {"assignment_version": 2}, content_type="application/json"
    )
    assert released.status_code == 200

    other = get_user_model().objects.create_user(username="rececao-seguinte")
    other_client = Client()
    other_client.force_login(other)
    assigned_again = other_client.post(
        claim_url, {"assignment_version": 3}, content_type="application/json"
    )
    stale_release = staff_client.post(
        release_url, {"assignment_version": 2}, content_type="application/json"
    )

    assert assigned_again.status_code == 200
    assert stale_release.status_code == 409
    thread["conversation"].refresh_from_db()
    assert thread["conversation"].assigned_to_id == other.id
    assert thread["conversation"].assignment_version == 4


@pytest.mark.django_db(transaction=True)
def test_five_simultaneous_claims_leave_one_audited_owner(thread):
    from apps.messaging import services

    users = [get_user_model().objects.create_user(username=f"equipa-{index}") for index in range(5)]
    race_start = threading.Barrier(len(users))
    results = []
    errors = []

    def claim(actor):
        try:
            connections.close_all()
            conversation = Conversation.objects.get(id=thread["conversation"].id)
            observed_assignment_version = conversation.assignment_version
            race_start.wait(timeout=5)
            result = services.claim_conversation(
                conversation=conversation,
                expected_assignment_version=observed_assignment_version,
                actor=actor,
            )
            results.append(result.assigned_to_id)
        except Exception as error:  # surfaced below
            errors.append(error)
        finally:
            connections.close_all()

    workers = [threading.Thread(target=claim, args=(user,)) for user in users]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(timeout=5)

    assert not any(worker.is_alive() for worker in workers)
    assert len(results) == 1
    assert results[0] in {user.id for user in users}
    assert len(errors) == 4
    assert all(error.__class__.__name__ == "ConflictError" for error in errors)
    thread["conversation"].refresh_from_db()
    assert thread["conversation"].assigned_to_id == results[0]
    assert thread["conversation"].assignment_version == 2
    assert (
        AuditEvent.objects.filter(
            action="UPDATE",
            entity_type="messaging.conversation",
            entity_id=thread["conversation"].id,
        ).count()
        == 1
    )


def test_inbox_rejects_unknown_filters(staff_client):
    assert staff_client.get("/api/v1/conversations", {"provider": "SMS"}).status_code == 400


@pytest.fixture
def appointment(contact, staff):
    start = timezone.now()
    return Appointment.objects.create(
        calendar=Calendar.objects.create(
            google_calendar_id="calendar-classification", label="Clínica"
        ),
        contact=contact,
        created_by=staff,
        starts_at=start,
        ends_at=start + timedelta(minutes=30),
        client_request_key=uuid.uuid4(),
    )


@pytest.mark.parametrize("reply", ["CONFIRMED", "CANCEL_REQUEST"])
def test_staff_classifies_a_linked_inbound_reply_without_changing_the_appointment(
    staff_client, staff, thread, appointment, reply
):
    before = (appointment.state, appointment.version, appointment.starts_at, appointment.ends_at)
    payload = {"appointment": str(appointment.id), "reply": reply}
    if reply == "CANCEL_REQUEST":
        payload.update(follow_up_owner=str(staff.id), follow_up_due_at="2026-09-25T10:00:00Z")

    response = staff_client.post(
        f"/api/v1/messages/{thread['message'].id}/classify",
        payload,
        content_type="application/json",
    )

    assert response.status_code == 200
    assert response.json()["appointment"] == str(appointment.id)
    assert response.json()["appointment_reply"] == reply
    appointment.refresh_from_db()
    assert (
        appointment.state,
        appointment.version,
        appointment.starts_at,
        appointment.ends_at,
    ) == before
    assert AuditEvent.objects.filter(
        actor=staff,
        action="UPDATE",
        entity_type="messaging.message",
        entity_id=thread["message"].id,
    ).exists()


@pytest.mark.parametrize("owned_by_actor", [True, False])
def test_classification_respects_the_agenda_personal_appointment_access_boundary(
    staff_client, staff, thread, appointment, owned_by_actor
):
    owner = (
        staff
        if owned_by_actor
        else get_user_model().objects.create_user(username="other-fictional-staff")
    )
    connection = GoogleCalendarConnection.objects.create(
        user=owner,
        google_subject="fictional-subject",
        account_email="fictional@example.test",
        refresh_token="fictional-grant",
        scopes="fictional-scope",
    )
    Appointment.objects.filter(id=appointment.id).update(
        calendar=None,
        personal_connection=connection,
        google_subject_at_booking="fictional-subject",
        personal_google_calendar_id="fictional-calendar",
    )
    if owned_by_actor:
        assert get_appointment(appointment_id=appointment.id, user=staff).id == appointment.id
    else:
        with pytest.raises(Http404):
            get_appointment(appointment_id=appointment.id, user=staff)
    response = staff_client.post(
        f"/api/v1/messages/{thread['message'].id}/classify",
        {"appointment": str(appointment.id), "reply": "CONFIRMED"},
        content_type="application/json",
    )
    assert response.status_code == (200 if owned_by_actor else 404)
    thread["message"].refresh_from_db()
    if owned_by_actor:
        assert thread["message"].appointment_id == appointment.id
    else:
        assert response.json()["error"]["code"] == "not_found"
        assert thread["message"].appointment_id is None
        assert thread["message"].appointment_reply is None
        assert not AuditEvent.objects.filter(entity_id=thread["message"].id).exists()


def test_staff_can_correct_a_reply_classification_and_the_audit_keeps_the_change(
    staff_client, staff, thread, appointment
):
    url = f"/api/v1/messages/{thread['message'].id}/classify"
    first = staff_client.post(
        url,
        {"appointment": str(appointment.id), "reply": "CONFIRMED"},
        content_type="application/json",
    )
    corrected = staff_client.post(
        url,
        {
            "appointment": str(appointment.id),
            "reply": "CHANGE_REQUEST",
            "follow_up_owner": str(staff.id),
            "follow_up_due_at": "2026-09-25T10:00:00Z",
        },
        content_type="application/json",
    )

    assert (first.status_code, corrected.status_code) == (200, 200)
    assert corrected.json()["appointment_reply"] == "CHANGE_REQUEST"
    assert (
        AuditEvent.objects.filter(
            actor=staff,
            action="UPDATE",
            entity_type="messaging.message",
            entity_id=thread["message"].id,
        ).count()
        == 2
    )


def test_classification_rejects_an_appointment_for_another_contact(staff_client, staff, thread):
    from apps.contacts.models import Contact

    other = Contact.objects.create(display_name="Outro contacto de teste", source="MANUAL")
    start = timezone.now()
    appointment = Appointment.objects.create(
        calendar=Calendar.objects.create(
            google_calendar_id="calendar-other-contact", label="Clínica"
        ),
        contact=other,
        created_by=staff,
        starts_at=start,
        ends_at=start + timedelta(minutes=30),
        client_request_key=uuid.uuid4(),
    )

    response = staff_client.post(
        f"/api/v1/messages/{thread['message'].id}/classify",
        {"appointment": str(appointment.id), "reply": "CONFIRMED"},
        content_type="application/json",
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "appointment_contact_mismatch"
    thread["message"].refresh_from_db()
    assert thread["message"].appointment_id is None


def test_classification_rejects_an_outbound_message(staff_client, staff, thread, appointment):
    message = Message.objects.create(
        conversation=thread["conversation"],
        channel_account=thread["identity"].channel_account,
        direction="OUTBOUND",
        state="SENT",
        body="Mensagem fictícia enviada.",
        client_request_key=uuid.uuid4(),
        sent_by=staff,
    )

    response = staff_client.post(
        f"/api/v1/messages/{message.id}/classify",
        {"appointment": str(appointment.id), "reply": "CONFIRMED"},
        content_type="application/json",
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "inbound_message_required"


def test_classification_requires_a_linked_conversation_contact(staff_client, thread, appointment):
    ChannelIdentity.objects.filter(id=thread["identity"].id).update(
        contact=None, link_state="UNLINKED"
    )

    response = staff_client.post(
        f"/api/v1/messages/{thread['message'].id}/classify",
        {"appointment": str(appointment.id), "reply": "CONFIRMED"},
        content_type="application/json",
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "linked_contact_required"
    thread["message"].refresh_from_db()
    assert (thread["message"].appointment_id, thread["message"].appointment_reply) == (None, None)


def test_relink_refuses_to_break_an_existing_reply_classification(
    staff_client, staff, thread, appointment
):
    from apps.contacts.models import Contact

    classified = staff_client.post(
        f"/api/v1/messages/{thread['message'].id}/classify",
        {"appointment": str(appointment.id), "reply": "CONFIRMED"},
        content_type="application/json",
    )
    other = Contact.objects.create(display_name="Novo contacto de teste", source="MANUAL")

    relink = staff_client.post(
        f"/api/v1/channel-identities/{thread['identity'].id}/link",
        {"contact": str(other.id), "version": 1},
        content_type="application/json",
    )

    assert classified.status_code == 200
    assert relink.status_code == 400
    assert relink.json()["error"]["code"] == "classified_message_contact_mismatch"
    thread["identity"].refresh_from_db()
    thread["message"].refresh_from_db()
    assert thread["identity"].contact_id == appointment.contact_id
    assert thread["message"].appointment_id == appointment.id


def test_classification_after_a_relink_refuses_the_prior_contacts_appointment(
    staff_client, thread, appointment
):
    from apps.contacts.models import Contact

    other = Contact.objects.create(display_name="Novo contacto de teste", source="MANUAL")
    relink = staff_client.post(
        f"/api/v1/channel-identities/{thread['identity'].id}/link",
        {"contact": str(other.id), "version": 1},
        content_type="application/json",
    )
    classified = staff_client.post(
        f"/api/v1/messages/{thread['message'].id}/classify",
        {"appointment": str(appointment.id), "reply": "CONFIRMED"},
        content_type="application/json",
    )

    assert relink.status_code == 200
    assert classified.status_code == 400
    assert classified.json()["error"]["code"] == "appointment_contact_mismatch"
    thread["message"].refresh_from_db()
    assert thread["message"].appointment_id is None


@pytest.mark.django_db(transaction=True)
def test_a_concurrent_relink_cannot_break_a_reply_classification(
    monkeypatch, staff, thread, appointment
):
    from apps.contacts.models import Contact
    from apps.messaging import services

    other = Contact.objects.create(display_name="Novo contacto concorrente", source="MANUAL")
    classification_locked = threading.Event()
    relink_started = threading.Event()
    release_classification = threading.Event()
    errors = []
    real_record_audit = services.record_audit

    def pause_classification_audit(**kwargs):
        if threading.current_thread().name == "classify":
            classification_locked.set()
            assert release_classification.wait(timeout=5)
        return real_record_audit(**kwargs)

    monkeypatch.setattr(services, "record_audit", pause_classification_audit)

    def classify():
        try:
            connections.close_all()
            services.classify_reply(
                message=Message.objects.get(id=thread["message"].id),
                appointment_id=appointment.id,
                reply="CONFIRMED",
                actor=staff,
            )
        except Exception as error:  # surfaced below
            errors.append(error)
        finally:
            connections.close_all()

    def relink():
        try:
            connections.close_all()
            relink_started.set()
            services.link_identity(
                identity=ChannelIdentity.objects.get(id=thread["identity"].id),
                contact_id=other.id,
                expected_version=1,
                actor=staff,
            )
        except Exception as error:  # surfaced below
            errors.append(error)
        finally:
            connections.close_all()

    classification = threading.Thread(target=classify, name="classify")
    classification.start()
    assert classification_locked.wait(timeout=5)
    relinking = threading.Thread(target=relink, name="relink")
    relinking.start()
    assert relink_started.wait(timeout=5)
    release_classification.set()
    classification.join(timeout=5)
    relinking.join(timeout=5)

    assert not classification.is_alive() and not relinking.is_alive()
    assert len(errors) == 1
    assert isinstance(errors[0], DomainError)
    assert errors[0].detail["code"] == "classified_message_contact_mismatch"
    thread["identity"].refresh_from_db()
    thread["message"].refresh_from_db()
    assert thread["identity"].contact_id == appointment.contact_id
    assert thread["message"].appointment_id == appointment.id


def create_conversation(
    *,
    provider,
    external_account_id,
    handle,
    contact=None,
    unread_count=0,
    minutes=0,
    conversation_id=None,
):
    account = ChannelAccount.objects.create(
        provider=provider, external_account_id=external_account_id, label="Canal de teste"
    )
    identity_fields = {
        "channel_account": account,
        "external_identity_id": f"identity-{external_account_id}",
        "display_handle": handle,
    }
    if contact is not None:
        identity_fields.update(contact=contact, link_state="LINKED")
    identity = ChannelIdentity.objects.create(**identity_fields)
    conversation_fields = {
        "channel_identity": identity,
        "unread_count": unread_count,
        "last_message_at": timezone.now() - timedelta(minutes=minutes),
    }
    if conversation_id is not None:
        conversation_fields["id"] = conversation_id
    return Conversation.objects.create(**conversation_fields)


def test_inbox_returns_persisted_conversations_newest_first_with_contact_summary(
    staff_client, contact
):
    older = create_conversation(
        provider="WHATSAPP",
        external_account_id="inbox-older",
        handle="Contato sem ligação",
        minutes=10,
    )
    newer = create_conversation(
        provider="INSTAGRAM",
        external_account_id="inbox-newer",
        handle="perfil-de-teste",
        contact=contact,
        unread_count=2,
        minutes=1,
    )

    page = staff_client.get("/api/v1/conversations").json()

    assert [row["id"] for row in page["results"]] == [str(newer.id), str(older.id)]
    assert page["results"][0]["last_message_at"] is not None
    assert page["results"][0] == {
        "id": str(newer.id),
        "channel_identity": str(newer.channel_identity_id),
        "identity_version": newer.channel_identity.version,
        "provider": "INSTAGRAM",
        "handle": "perfil-de-teste",
        "display_name": contact.display_name,
        "contact": str(contact.id),
        "contact_name": contact.display_name,
        "link_state": "LINKED",
        "state": "OPEN",
        "waiting_on": "NONE",
        "unread_count": 2,
        "unread_revision": 0,
        "assignment_version": 1,
        "last_message_at": page["results"][0]["last_message_at"],
        "last_inbound_at": None,
        "assigned_to": None,
        "last_message": None,
    }


def test_inbox_filters_persisted_conversations(staff_client, contact):
    matching = create_conversation(
        provider="WHATSAPP",
        external_account_id="inbox-filter-match",
        handle="whatsapp-teste",
        contact=contact,
        unread_count=1,
    )
    create_conversation(
        provider="INSTAGRAM",
        external_account_id="inbox-filter-other",
        handle="instagram-teste",
        unread_count=1,
    )
    read = create_conversation(
        provider="WHATSAPP",
        external_account_id="inbox-filter-read",
        handle="whatsapp-lido",
    )
    archived = create_conversation(
        provider="WHATSAPP",
        external_account_id="inbox-filter-archived",
        handle="arquivo-teste",
    )
    archived.state = "ARCHIVED"
    archived.save(update_fields=["state"])

    page = staff_client.get(
        "/api/v1/conversations", {"provider": "WHATSAPP", "unread_only": "true"}
    ).json()

    assert [row["id"] for row in page["results"]] == [str(matching.id)]

    all_whatsapp = staff_client.get("/api/v1/conversations", {"provider": "WHATSAPP"}).json()

    assert str(read.id) in [row["id"] for row in all_whatsapp["results"]]

    archived_page = staff_client.get("/api/v1/conversations", {"state": "ARCHIVED"}).json()

    assert [row["id"] for row in archived_page["results"]] == [str(archived.id)]


def test_inbox_breaks_timestamp_ties_and_places_missing_activity_last(staff_client):
    tied_at = timezone.now()
    lower = create_conversation(
        provider="WHATSAPP",
        external_account_id="inbox-tie-lower",
        handle="tie-lower",
        conversation_id=uuid.UUID(int=1),
    )
    higher = create_conversation(
        provider="WHATSAPP",
        external_account_id="inbox-tie-higher",
        handle="tie-higher",
        conversation_id=uuid.UUID(int=2),
    )
    missing_activity = create_conversation(
        provider="WHATSAPP", external_account_id="inbox-no-activity", handle="sem-atividade"
    )
    Conversation.objects.filter(id__in=[lower.id, higher.id]).update(last_message_at=tied_at)
    Conversation.objects.filter(id=missing_activity.id).update(last_message_at=None)

    page = staff_client.get("/api/v1/conversations").json()

    assert [row["id"] for row in page["results"]] == [
        str(higher.id),
        str(lower.id),
        str(missing_activity.id),
    ]


def test_conversation_history_reads_only_its_messages_newest_first(staff_client, thread):
    first = thread["message"]
    first.sent_at = timezone.now() - timedelta(minutes=2)
    first.save(update_fields=["sent_at"])
    newest = Message.objects.create(
        conversation=thread["conversation"],
        channel_account=thread["identity"].channel_account,
        direction="INBOUND",
        state="RECEIVED",
        body="Mensagem fictícia mais recente",
        sent_at=timezone.now() - timedelta(minutes=1),
    )
    other = create_conversation(
        provider="MESSENGER", external_account_id="other-history", handle="outro-contacto"
    )
    Message.objects.create(
        conversation=other,
        channel_account=other.channel_identity.channel_account,
        direction="INBOUND",
        state="RECEIVED",
        body="Mensagem de outra conversa",
    )

    page = staff_client.get(
        f"/api/v1/conversations/{thread['conversation'].id}/messages", {"page_size": 1}
    ).json()

    assert [row["id"] for row in page["results"]] == [str(newest.id)]
    assert page["count"] == 2
    assert page["next"] is not None

    second_page = staff_client.get(
        f"/api/v1/conversations/{thread['conversation'].id}/messages", {"page": 2, "page_size": 1}
    ).json()

    assert [row["id"] for row in second_page["results"]] == [str(first.id)]


def test_unknown_conversation_history_is_404(staff_client):
    response = staff_client.get(f"/api/v1/conversations/{uuid.uuid4()}/messages")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_conversation_history_breaks_equal_timestamp_ties_by_message_id(staff_client, thread):
    tied_at = timezone.now()
    first = thread["message"]
    first.sent_at = tied_at - timedelta(minutes=1)
    first.save(update_fields=["sent_at"])
    lower = Message.objects.create(
        id=uuid.UUID(int=1),
        conversation=thread["conversation"],
        channel_account=thread["identity"].channel_account,
        direction="INBOUND",
        state="RECEIVED",
        sent_at=tied_at,
    )
    higher = Message.objects.create(
        id=uuid.UUID(int=2),
        conversation=thread["conversation"],
        channel_account=thread["identity"].channel_account,
        direction="INBOUND",
        state="RECEIVED",
        sent_at=tied_at,
    )

    page = staff_client.get(f"/api/v1/conversations/{thread['conversation'].id}/messages").json()

    assert [row["id"] for row in page["results"]] == [
        str(higher.id),
        str(lower.id),
        str(first.id),
    ]


@pytest.mark.parametrize(
    ("path", "body", "field"),
    [
        ("/api/v1/conversations/{conversation}/messages", {"body": "Olá"}, "client_request_key"),
        ("/api/v1/conversations/{conversation}/claim", {}, "assignment_version"),
        ("/api/v1/channel-identities/{identity}/link", {"contact": "x", "version": 1}, "contact"),
        (
            "/api/v1/messages/{message}/classify",
            {"appointment": "{key}", "reply": "MAYBE"},
            "reply",
        ),
    ],
)
def test_inbox_writes_validate_their_input(staff_client, thread, path, body, field):
    values = {
        "conversation": thread["conversation"].id,
        "identity": thread["identity"].id,
        "message": thread["message"].id,
        "key": uuid.uuid4(),
    }
    body = {k: v.format(**values) if isinstance(v, str) else v for k, v in body.items()}

    response = staff_client.post(path.format(**values), body, content_type="application/json")

    assert response.status_code == 400
    assert field in response.json()["error"]["details"]


def test_unknown_conversation_is_404(staff_client):
    assert (
        staff_client.post(
            f"/api/v1/conversations/{uuid.uuid4()}/read",
            {"unread_revision": 0},
            content_type="application/json",
        ).status_code
        == 404
    )


def test_meta_subscription_handshake(client, settings):
    settings.META_VERIFY_TOKEN = "token-de-teste"
    params = {"hub.mode": "subscribe", "hub.challenge": "1158201444"}

    ok = client.get(
        "/api/v1/webhooks/meta/whatsapp", {**params, "hub.verify_token": "token-de-teste"}
    )
    wrong = client.get("/api/v1/webhooks/meta/whatsapp", {**params, "hub.verify_token": "outro"})

    assert (ok.status_code, ok.content) == (200, b"1158201444")
    assert wrong.status_code == 403
    assert wrong.json()["error"]["code"] == "permission_denied"


def test_handshake_fails_closed_without_a_configured_token(client, settings):
    settings.META_VERIFY_TOKEN = ""
    params = {"hub.mode": "subscribe", "hub.challenge": "1", "hub.verify_token": ""}

    assert client.get("/api/v1/webhooks/meta/whatsapp", params).status_code == 403


def test_webhooks_only_accept_known_sources(client):
    response = client.post("/api/v1/webhooks/meta/sms", b"{}", content_type="application/json")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_an_invalid_signature_is_403_in_the_shared_format(client, monkeypatch):
    from apps.messaging import services

    monkeypatch.setattr(services, "store_webhook", lambda **kwargs: None)

    response = client.post("/api/v1/webhooks/meta/whatsapp", b"{}", content_type="application/json")

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "permission_denied"


@pytest.mark.parametrize(
    ("source", "provider"),
    [("whatsapp", "META_WHATSAPP"), ("instagram", "META_INSTAGRAM"), ("leadgen", "META_LEADGEN")],
)
def test_webhook_posts_hand_the_raw_body_and_signature_to_the_store(
    client, monkeypatch, source, provider
):
    from apps.messaging import services

    calls = []
    monkeypatch.setattr(
        services, "store_webhook", lambda **kwargs: calls.append(kwargs) or object()
    )
    body = b'{"entry": [{"id": "1"}]}'

    response = client.post(
        f"/api/v1/webhooks/meta/{source}",
        body,
        content_type="application/json",
        HTTP_X_HUB_SIGNATURE_256="sha256=abc",
    )

    assert response.status_code == 200
    assert calls == [{"provider": provider, "body": body, "signature": "sha256=abc"}]
