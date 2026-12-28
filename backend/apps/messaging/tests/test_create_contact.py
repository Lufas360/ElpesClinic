"""Creating the person behind a conversation (RF-02, RF-03, TEE-8); fictional data."""

import uuid

import pytest

from apps.contacts.models import Contact, DuplicateCandidate
from apps.core.errors import DomainError
from apps.core.models import AuditEvent
from apps.core.tests.races import at_once
from apps.messaging.models import ChannelAccount, ChannelIdentity, Conversation
from apps.messaging.services import classify_identity, create_contact_for_identity

pytestmark = pytest.mark.django_db


def conversation(provider="WHATSAPP", external_id="351912345678"):
    account = ChannelAccount.objects.create(
        provider=provider, external_account_id=f"create-{provider}", label=provider
    )
    identity = ChannelIdentity.objects.create(
        channel_account=account, external_identity_id=external_id, display_handle="Rui (WhatsApp)"
    )
    return Conversation.objects.create(channel_identity=identity)


def create(client, identity, name="Rui Fictício", version=1):
    return client.post(
        f"/api/v1/channel-identities/{identity.id}/contact",
        {"display_name": name, "version": version},
        content_type="application/json",
    )


@pytest.mark.parametrize(
    ("provider", "external_id", "phone"),
    [
        ("WHATSAPP", "351912345678", "+351912345678"),
        ("WHATSAPP", "12345", None),  # not a number we can store
        ("INSTAGRAM", "351912345678", None),  # an id, never a phone
        ("MESSENGER", "987654321", None),
    ],
)
def test_the_channel_is_the_source_and_the_conversation_is_linked(
    staff_client, staff, provider, external_id, phone
):
    thread = conversation(provider, external_id)

    response = create(staff_client, thread.channel_identity)

    assert response.status_code == 201
    linked = response.json()
    assert (linked["link_state"], linked["contact_name"], linked["version"]) == (
        "LINKED",
        "Rui Fictício",
        2,
    )
    contact = Contact.objects.get()
    assert (str(contact.id), contact.source, contact.phone) == (linked["contact"], provider, phone)
    assert contact.journey_card.stage == "NOVO_CONTACTO"
    (shown,) = staff_client.get("/api/v1/conversations").json()["results"]
    assert (shown["id"], shown["display_name"]) == (str(thread.id), "Rui Fictício")
    assert set(AuditEvent.objects.values_list("action", "entity_type", "actor", "ip_address")) == {
        ("CREATE", "contacts.contact", staff.id, None),
        ("LINK", "messaging.channelidentity", staff.id, "127.0.0.1"),
    }


def test_a_number_another_contact_has_is_flagged_not_merged(staff_client, contact):
    identity = classify_identity(identity=conversation(external_id="351910000001").channel_identity)
    assert identity.link_state == "NEEDS_REVIEW"

    response = create(staff_client, identity, version=identity.version)

    assert response.status_code == 201
    assert response.json()["contact"] != str(contact.id)
    assert DuplicateCandidate.objects.get().reasons == ["PHONE"]


def test_when_the_conversation_changed_meanwhile_no_contact_is_left_behind(staff_client):
    identity = conversation().channel_identity
    ChannelIdentity.objects.filter(id=identity.id).update(version=2)

    assert create(staff_client, identity).status_code == 409

    assert not Contact.objects.exists()
    assert not AuditEvent.objects.exists()


def test_a_conversation_that_has_a_contact_gets_no_other_one(staff_client, staff):
    identity = conversation().channel_identity
    first = create(staff_client, identity).json()

    response = create(staff_client, identity, name="Outra Fictícia", version=first["version"])

    assert (response.status_code, response.json()["error"]["code"]) == (400, "already_linked")
    with pytest.raises(DomainError):  # a copy read before the link says it has no contact
        create_contact_for_identity(
            identity=identity,
            display_name="Outra Fictícia",
            expected_version=first["version"],
            actor=staff,
        )
    assert create(staff_client, identity, version=1).status_code == 409
    identity.refresh_from_db()
    assert (str(identity.contact_id), identity.version) == (first["contact"], first["version"])
    assert Contact.objects.count() == 1


@pytest.mark.django_db(transaction=True)
def test_two_people_creating_the_same_person_at_once_make_one_contact(staff):
    identity = conversation().channel_identity

    def work():
        return create_contact_for_identity(
            identity=identity, display_name="Rui Fictício", expected_version=1, actor=staff
        )

    outcomes = at_once(work, work)

    assert sorted(type(outcome).__name__ for outcome in outcomes) == [
        "ChannelIdentity",
        "ConflictError",
    ]
    assert Contact.objects.count() == 1


def test_a_name_a_known_conversation_and_sign_in_are_required(client, staff):
    identity = conversation().channel_identity
    assert create(client, identity).status_code == 401

    client.force_login(staff)
    assert "display_name" in create(client, identity, name=" ").json()["error"]["details"]
    identity.id = uuid.uuid4()
    assert create(client, identity).status_code == 404
    assert not Contact.objects.exists()
