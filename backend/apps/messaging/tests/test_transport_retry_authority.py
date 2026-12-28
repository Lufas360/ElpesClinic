"""A newly retryable pre-dispatch failure must not bypass shared-inbox ownership."""

import uuid

import pytest
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from apps.accounts.models import User
from apps.integrations import providers
from apps.integrations.errors import ProviderUnavailable
from apps.integrations.meta import FakeMessaging
from apps.messaging.models import ChannelAccount, ChannelIdentity, Conversation, Message
from apps.messaging.services import _claim_delivery, send_message

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("reassign", [False, True])
def test_pre_dispatch_retry_requires_current_owner(monkeypatch, staff, reassign):
    account = ChannelAccount.objects.create(provider="WHATSAPP", external_account_id="fictional-wa")
    identity = ChannelIdentity.objects.create(
        channel_account=account, external_identity_id="fictional-peer"
    )
    conversation = Conversation.objects.create(
        channel_identity=identity, assigned_to=staff, last_inbound_at=timezone.now()
    )
    adapter = FakeMessaging()
    calls = []

    def offline(**kwargs):
        calls.append(kwargs["request_key"])
        raise ProviderUnavailable(dispatched=False)

    monkeypatch.setattr(adapter, "send_text", offline)
    monkeypatch.setattr(providers, "messaging", lambda provider=None: adapter)
    key = uuid.uuid4()
    first = send_message(
        conversation=conversation, body="Teste fictício.", client_request_key=key, actor=staff
    )
    assert (first.state, first.error_code) == ("PENDING", "provider_unreachable")

    replacement = User.objects.create_user(username="fictional-other") if reassign else None
    Conversation.objects.filter(id=conversation.id).update(assigned_to=replacement)

    with pytest.raises(PermissionDenied):
        send_message(
            conversation=conversation, body="Teste fictício.", client_request_key=key, actor=staff
        )

    assert calls == [key]
    assert Message.objects.count() == 1
    first.refresh_from_db()
    assert (first.state, first.error_code) == ("PENDING", "provider_unreachable")


@pytest.mark.parametrize("owner", ["same", "released", "reassigned"])
def test_stale_initial_claim_cannot_redispatch_a_later_pre_dispatch_failure(staff, owner):
    account = ChannelAccount.objects.create(
        provider="WHATSAPP", external_account_id="fictional-race"
    )
    identity = ChannelIdentity.objects.create(
        channel_account=account, external_identity_id="fictional-peer"
    )
    conversation = Conversation.objects.create(
        channel_identity=identity, assigned_to=staff, last_inbound_at=timezone.now()
    )
    first = Message.objects.create(
        conversation=conversation,
        channel_account=account,
        direction="OUTBOUND",
        state="PENDING",
        sent_by=staff,
        client_request_key=uuid.uuid4(),
    )
    stale = Message.objects.get(id=first.id)  # Request A pauses before claiming.
    assert _claim_delivery(message=first)  # Request B wins the first claim.
    Message.objects.filter(id=first.id).update(error_code="provider_unreachable")
    if owner != "same":
        replacement = (
            User.objects.create_user(username="fictional-race-other")
            if owner == "reassigned"
            else None
        )
        Conversation.objects.filter(id=conversation.id).update(assigned_to=replacement)

    assert not _claim_delivery(message=stale)
    stale.refresh_from_db()
    assert (stale.state, stale.error_code) == ("PENDING", "provider_unreachable")
