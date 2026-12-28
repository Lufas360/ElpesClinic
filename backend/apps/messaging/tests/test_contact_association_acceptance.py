"""Persisted staff-API acceptance; no live provider or browser success is implied."""

import pytest
from django.test import Client

from apps.contacts.models import Contact
from apps.messaging.models import ChannelAccount, ChannelIdentity, Conversation, Message

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("unlink_index", range(4))
def test_two_numbers_and_matching_channel_names_share_contact_without_combining_history(
    staff_client, staff, contact, unlink_index
):
    accounts = {
        provider: ChannelAccount.objects.create(
            provider=provider, external_account_id=f"fictional-{provider}", label="Canal fictício"
        )
        for provider in ["WHATSAPP", "INSTAGRAM", "MESSENGER"]
    }
    records = []
    for index, provider in enumerate(["WHATSAPP", "WHATSAPP", "INSTAGRAM", "MESSENGER"]):
        identity = ChannelIdentity.objects.create(
            channel_account=accounts[provider],
            external_identity_id=(
                f"1202555013{index}" if provider == "WHATSAPP" else f"fictional-sender-{index}"
            ),
            display_handle="Mesmo nome fictício",
        )
        conversation = Conversation.objects.create(channel_identity=identity)
        message = Message.objects.create(
            conversation=conversation,
            channel_account=accounts[provider],
            direction="INBOUND",
            state="RECEIVED",
            body=f"Mensagem fictícia isolada {index}",
        )
        response = staff_client.post(
            f"/api/v1/channel-identities/{identity.id}/link",
            {"version": 1, "contact": str(contact.id)},
            content_type="application/json",
        )
        assert response.status_code == 200
        records.append((identity, conversation, message))

    # A new reader has neither browser/query cache nor the writer's session state.
    reader = Client()
    reader.force_login(staff)
    before = {row["id"]: row for row in reader.get("/api/v1/conversations").json()["results"]}
    assert len(before) == 4
    assert {row["display_name"] for row in before.values()} == {contact.display_name}
    assert {row["contact"] for row in before.values()} == {str(contact.id)}

    target = records[unlink_index][0]
    url = f"/api/v1/channel-identities/{target.id}/unlink"
    assert reader.post(url, {"version": 1}, content_type="application/json").status_code == 409
    assert reader.post(url, {"version": 2}, content_type="application/json").status_code == 200
    # A lost response retried with the same version cannot mutate twice.
    assert reader.post(url, {"version": 2}, content_type="application/json").status_code == 409

    after = {row["id"]: row for row in staff_client.get("/api/v1/conversations").json()["results"]}
    assert set(before) == set(after)
    assert Contact.objects.filter(id=contact.id).exists()
    for identity, conversation, message in records:
        identity.refresh_from_db()
        row = after[str(conversation.id)]
        assert row["channel_identity"] == str(identity.id)
        assert not any("candidate" in key for key in row)
        if identity.id == target.id:
            assert (identity.contact_id, row["contact"], row["identity_version"]) == (None, None, 3)
            assert row["display_name"] == "Mesmo nome fictício"
        else:
            assert (identity.contact_id, row["contact"], row["identity_version"]) == (
                contact.id,
                str(contact.id),
                2,
            )
        history = reader.get(f"/api/v1/conversations/{conversation.id}/messages").json()["results"]
        assert [item["id"] for item in history] == [str(message.id)]
        assert history[0]["body"] == message.body
