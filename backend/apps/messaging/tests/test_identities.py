import pytest
from django.db import IntegrityError, transaction

from apps.contacts.models import ANONYMIZED_NAME, Contact
from apps.core.models import AuditEvent
from apps.messaging.models import ChannelAccount, ChannelIdentity, Conversation, Message
from apps.messaging.services import classify_identity

pytestmark = pytest.mark.django_db


@pytest.fixture
def whatsapp():
    return ChannelAccount.objects.create(
        provider="WHATSAPP", external_account_id="1", label="Receção"
    )


@pytest.fixture
def identity(whatsapp):
    return ChannelIdentity.objects.create(
        channel_account=whatsapp, external_identity_id="351910000099", display_handle="Rui"
    )


def link(client, identity, contact, version=1):
    return client.post(
        f"/api/v1/channel-identities/{identity.id}/link",
        {"contact": str(contact.id), "version": version},
        content_type="application/json",
    )


def unlink(client, identity, version):
    return client.post(
        f"/api/v1/channel-identities/{identity.id}/unlink",
        {"version": version},
        content_type="application/json",
    )


def test_identities_are_namespaced_by_channel_account(whatsapp, identity):
    other = ChannelAccount.objects.create(
        provider="WHATSAPP", external_account_id="2", label="Direção"
    )
    ChannelIdentity.objects.create(channel_account=other, external_identity_id="351910000099")
    with transaction.atomic(), pytest.raises(IntegrityError):
        ChannelIdentity.objects.create(
            channel_account=whatsapp, external_identity_id="351910000099"
        )


def test_an_unknown_number_stays_unlinked(identity):
    assert classify_identity(identity=identity).link_state == "UNLINKED"


def test_a_known_number_waits_for_review_and_is_never_linked(whatsapp, contact):
    identity = ChannelIdentity.objects.create(
        channel_account=whatsapp, external_identity_id="351910000001"
    )

    identity = classify_identity(identity=identity)

    assert (identity.link_state, identity.contact_id) == ("NEEDS_REVIEW", None)


def test_instagram_identities_are_never_matched_by_number(contact):
    account = ChannelAccount.objects.create(
        provider="INSTAGRAM", external_account_id="9", label="Instagram"
    )
    identity = ChannelIdentity.objects.create(
        channel_account=account, external_identity_id="351910000001"
    )

    assert classify_identity(identity=identity).link_state == "UNLINKED"


@pytest.mark.parametrize("start", ["UNLINKED", "NEEDS_REVIEW"])
def test_staff_link_an_identity_and_the_conversation_stays(
    staff_client, staff, identity, contact, start
):
    ChannelIdentity.objects.filter(id=identity.id).update(link_state=start)
    conversation = Conversation.objects.create(channel_identity=identity)
    Message.objects.create(
        conversation=conversation,
        channel_account=identity.channel_account,
        direction="INBOUND",
        state="RECEIVED",
    )

    response = link(staff_client, identity, contact)

    assert response.status_code == 200
    body = response.json()
    assert (body["link_state"], body["contact"], body["version"]) == ("LINKED", str(contact.id), 2)
    assert body["contact_name"] == "Ana Teste"
    identity.refresh_from_db()
    assert identity.linked_by == staff
    assert conversation.messages.count() == 1
    assert Conversation.objects.get().channel_identity_id == identity.id


def test_staff_relink_and_unlink(staff_client, identity, contact):
    other = Contact.objects.create(display_name="Rita Exemplo", source="MANUAL")
    link(staff_client, identity, contact)

    relinked = link(staff_client, identity, other, version=2).json()
    unlinked = unlink(staff_client, identity, version=3).json()

    assert (relinked["contact"], relinked["version"]) == (str(other.id), 3)
    assert (unlinked["link_state"], unlinked["contact"], unlinked["version"]) == (
        "UNLINKED",
        None,
        4,
    )
    identity.refresh_from_db()
    assert (identity.linked_by, identity.linked_at) == (None, None)


def test_the_audit_records_the_state_actually_replaced(staff, identity, contact):
    from apps.messaging.services import link_identity

    stale = ChannelIdentity.objects.get(id=identity.id)
    other = Contact.objects.create(display_name="Rita Exemplo", source="MANUAL")
    link_identity(identity=identity, contact_id=contact.id, expected_version=1, actor=staff)

    link_identity(identity=stale, contact_id=other.id, expected_version=2, actor=staff)

    relink = AuditEvent.objects.exclude(changes__contact__0=None).get()
    assert relink.changes == {
        "link_state": ["LINKED", "LINKED"],
        "contact": [str(contact.id), str(other.id)],
    }


@pytest.mark.parametrize("start", ["UNLINKED", "NEEDS_REVIEW"])
def test_only_a_linked_identity_can_be_unlinked(staff_client, identity, start):
    ChannelIdentity.objects.filter(id=identity.id).update(link_state=start)

    response = unlink(staff_client, identity, version=1)

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "not_linked"
    identity.refresh_from_db()
    assert (identity.link_state, identity.version) == (start, 1)
    assert not AuditEvent.objects.exists()


def test_a_stale_version_is_refused(staff_client, identity, contact):
    other = Contact.objects.create(display_name="Rita Exemplo", source="MANUAL")
    link(staff_client, identity, contact)

    response = link(staff_client, identity, other, version=1)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"
    identity.refresh_from_db()
    assert identity.contact_id == contact.id
    assert AuditEvent.objects.filter(action="LINK").count() == 1


@pytest.mark.parametrize("state", ["anonymized", "merged"])
def test_anonymized_or_merged_contacts_cannot_be_linked(staff_client, identity, contact, state):
    if state == "anonymized":
        target = Contact.objects.create(
            display_name=ANONYMIZED_NAME, source="MANUAL", anonymized_at="2026-09-01T00:00Z"
        )
    else:
        target = Contact.objects.create(
            display_name="Ana Duplicada", source="MANUAL", merged_into=contact
        )

    response = link(staff_client, identity, target)

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "contact_unavailable"
    identity.refresh_from_db()
    assert (identity.link_state, identity.version) == ("UNLINKED", 1)
    assert not AuditEvent.objects.exists()


def test_unknown_identity_or_contact_is_404(staff_client, identity, contact):
    missing = Contact(display_name="Ninguém")
    assert link(staff_client, identity, missing).status_code == 404
    assert link(staff_client, ChannelIdentity(), contact).status_code == 404


def test_signed_out_staff_cannot_link_or_unlink(client, identity, contact):
    assert link(client, identity, contact).status_code == 401
    assert unlink(client, identity, version=1).status_code == 401
    identity.refresh_from_db()
    assert identity.version == 1


def test_each_change_is_audited_without_message_content(staff_client, staff, identity, contact):
    link(staff_client, identity, contact, version=1)
    unlink(staff_client, identity, version=2)

    linked, unlinked = (AuditEvent.objects.get(action=a) for a in ("LINK", "UNLINK"))
    assert (linked.action, linked.actor, linked.entity_id) == ("LINK", staff, identity.id)
    assert linked.changes == {
        "link_state": ["UNLINKED", "LINKED"],
        "contact": [None, str(contact.id)],
    }
    assert linked.ip_address == "127.0.0.1"
    assert unlinked.action == "UNLINK"
    assert unlinked.changes["contact"] == [str(contact.id), None]
    assert "body" not in str(linked.changes) + str(unlinked.changes)


def test_the_review_list_shows_only_identities_waiting_oldest_first(
    staff_client, whatsapp, identity, contact
):
    first = ChannelIdentity.objects.create(
        channel_account=whatsapp, external_identity_id="351910000101", link_state="NEEDS_REVIEW"
    )
    second = ChannelIdentity.objects.create(
        channel_account=whatsapp, external_identity_id="351910000102", link_state="NEEDS_REVIEW"
    )
    ChannelIdentity.objects.filter(id=first.id).update(created_at="2026-09-01T00:00Z")
    ChannelIdentity.objects.create(
        channel_account=whatsapp,
        external_identity_id="351910000103",
        link_state="LINKED",
        contact=contact,
    )

    response = staff_client.get("/api/v1/channel-identities/review")

    assert response.status_code == 200
    rows = response.json()["results"]
    assert [row["id"] for row in rows] == [str(first.id), str(second.id)]
    assert rows[0]["provider"] == "WHATSAPP"
