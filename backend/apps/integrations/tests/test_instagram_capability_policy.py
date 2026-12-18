import uuid
from datetime import UTC, datetime, timedelta

import pytest

from apps.integrations import providers
from apps.integrations.meta import (
    FakeInstagramMessaging,
    FakeMessaging,
    InstagramAccessProfile,
    InstagramAccountType,
    InstagramAction,
    InstagramAdditionalPermission,
    InstagramHistoryAvailability,
    InstagramLoginRoute,
    InstagramMessagePermission,
    InstagramReadinessReason,
    InstagramReplyDecision,
    InstagramReplyRejected,
    InstagramReplyRequest,
    InstagramRoutePermission,
    InstagramValidationMode,
    evaluate_instagram_readiness,
    evaluate_instagram_reply,
    report_instagram_history,
)

NOW = datetime(2026, 9, 24, 9, 0, tzinfo=UTC)


def professional_profile(
    permission=InstagramMessagePermission.GRANTED, *, additional_permissions=frozenset()
):
    return InstagramAccessProfile(
        account_type=InstagramAccountType.PROFESSIONAL,
        message_permission=permission,
        additional_permissions=additional_permissions,
    )


def test_professional_account_with_granted_message_permission_is_mock_only_ready():
    readiness = evaluate_instagram_readiness(professional_profile())

    assert readiness.text_inbound_available
    assert readiness.text_reply_available
    assert readiness.validation_mode is InstagramValidationMode.MOCK_ONLY
    assert readiness.reason is None


@pytest.mark.parametrize(
    ("profile", "reason"),
    [
        (
            InstagramAccessProfile(
                account_type=InstagramAccountType.CONSUMER,
                message_permission=InstagramMessagePermission.GRANTED,
                additional_permissions=frozenset(InstagramAdditionalPermission),
            ),
            InstagramReadinessReason.PROFESSIONAL_ACCOUNT_REQUIRED,
        ),
        (
            professional_profile(
                InstagramMessagePermission.MISSING,
                additional_permissions=frozenset(InstagramAdditionalPermission),
            ),
            InstagramReadinessReason.MESSAGE_PERMISSION_MISSING,
        ),
        (
            professional_profile(
                InstagramMessagePermission.REVOKED,
                additional_permissions=frozenset(InstagramAdditionalPermission),
            ),
            InstagramReadinessReason.MESSAGE_PERMISSION_REVOKED,
        ),
    ],
)
def test_unready_access_has_a_stable_reason_that_unrelated_permissions_do_not_replace(
    profile, reason
):
    readiness = evaluate_instagram_readiness(profile)

    assert not readiness.text_inbound_available
    assert not readiness.text_reply_available
    assert readiness.validation_mode is InstagramValidationMode.MOCK_ONLY
    assert readiness.reason is reason


def test_a_grant_for_another_login_route_does_not_make_the_selected_route_ready():
    profile = InstagramAccessProfile(
        account_type=InstagramAccountType.PROFESSIONAL,
        message_permission=InstagramMessagePermission.GRANTED,
        selected_login_route=InstagramLoginRoute.INSTAGRAM_LOGIN,
        route_permissions=(
            InstagramRoutePermission(
                InstagramLoginRoute.FACEBOOK_LOGIN, InstagramMessagePermission.GRANTED
            ),
        ),
    )

    readiness = evaluate_instagram_readiness(profile)

    assert not readiness.text_reply_available
    assert readiness.reason is InstagramReadinessReason.MESSAGE_PERMISSION_MISSING


@pytest.mark.parametrize(
    ("permissions", "reason"),
    [
        (
            (
                InstagramRoutePermission(
                    InstagramLoginRoute.INSTAGRAM_LOGIN, InstagramMessagePermission.GRANTED
                ),
                InstagramRoutePermission(
                    InstagramLoginRoute.INSTAGRAM_LOGIN, InstagramMessagePermission.REVOKED
                ),
            ),
            InstagramReadinessReason.MESSAGE_PERMISSION_REVOKED,
        ),
        (
            (
                InstagramRoutePermission(
                    InstagramLoginRoute.INSTAGRAM_LOGIN, InstagramMessagePermission.GRANTED
                ),
                InstagramRoutePermission(
                    InstagramLoginRoute.INSTAGRAM_LOGIN, InstagramMessagePermission.GRANTED
                ),
            ),
            InstagramReadinessReason.MESSAGE_PERMISSION_MISSING,
        ),
    ],
)
def test_duplicate_selected_route_permissions_fail_closed(permissions, reason):
    profile = InstagramAccessProfile(
        account_type=InstagramAccountType.PROFESSIONAL,
        message_permission=InstagramMessagePermission.GRANTED,
        route_permissions=permissions,
    )

    assert evaluate_instagram_readiness(profile).reason is reason


def test_text_reply_requires_recipient_initiation_before_a_provider_attempt():
    evaluation = evaluate_instagram_reply(
        InstagramReplyRequest(
            readiness=evaluate_instagram_readiness(professional_profile()),
            qualifying_inbound_at=[],
            action=InstagramAction.TEXT_REPLY,
            evaluated_at=NOW,
        )
    )

    assert evaluation.decision is InstagramReplyDecision.RECIPIENT_INITIATION_REQUIRED
    assert evaluation.connection_available
    assert evaluation.readiness_reason is None


def test_reply_window_includes_exactly_twenty_four_hours_but_not_one_instant_older():
    readiness = evaluate_instagram_readiness(professional_profile())

    exact_boundary = evaluate_instagram_reply(
        InstagramReplyRequest(
            readiness=readiness,
            qualifying_inbound_at=[NOW - timedelta(hours=24)],
            action=InstagramAction.TEXT_REPLY,
            evaluated_at=NOW,
        )
    )
    one_instant_older = evaluate_instagram_reply(
        InstagramReplyRequest(
            readiness=readiness,
            qualifying_inbound_at=[NOW - timedelta(hours=24, microseconds=1)],
            action=InstagramAction.TEXT_REPLY,
            evaluated_at=NOW,
        )
    )

    assert exact_boundary.decision is InstagramReplyDecision.ALLOWED
    assert one_instant_older.decision is InstagramReplyDecision.REPLY_WINDOW_EXPIRED


def test_older_out_of_order_inbound_cannot_reopen_a_window_and_future_time_is_rejected():
    readiness = evaluate_instagram_readiness(professional_profile())

    latest_inbound_wins = evaluate_instagram_reply(
        InstagramReplyRequest(
            readiness=readiness,
            qualifying_inbound_at=[NOW - timedelta(hours=1), NOW - timedelta(hours=25)],
            action=InstagramAction.TEXT_REPLY,
            evaluated_at=NOW,
        )
    )
    future_timestamp = evaluate_instagram_reply(
        InstagramReplyRequest(
            readiness=readiness,
            qualifying_inbound_at=[NOW - timedelta(hours=1), NOW + timedelta(microseconds=1)],
            action=InstagramAction.TEXT_REPLY,
            evaluated_at=NOW,
        )
    )

    assert latest_inbound_wins.decision is InstagramReplyDecision.ALLOWED
    assert future_timestamp.decision is InstagramReplyDecision.INVALID_INBOUND_TIMESTAMP


def test_unsupported_action_keeps_an_otherwise_ready_connection_available():
    evaluation = evaluate_instagram_reply(
        InstagramReplyRequest(
            readiness=evaluate_instagram_readiness(professional_profile()),
            qualifying_inbound_at=[NOW - timedelta(minutes=1)],
            action=InstagramAction.MEDIA_REPLY,
            evaluated_at=NOW,
        )
    )

    assert evaluation.decision is InstagramReplyDecision.UNSUPPORTED_ACTION
    assert evaluation.connection_available
    assert evaluation.readiness_reason is None


@pytest.mark.parametrize(
    ("availability", "provider_history_available"),
    [
        (InstagramHistoryAvailability.PARTIAL, True),
        (InstagramHistoryAvailability.UNAVAILABLE, False),
    ],
)
def test_partial_or_unavailable_history_declares_a_gap_instead_of_empty_or_complete(
    availability, provider_history_available
):
    report = report_instagram_history(availability)

    assert report.provider_history_available is provider_history_available
    assert not report.complete
    assert report.gap_declared


def test_fake_provider_registry_selects_the_instagram_mock_without_replacing_whatsapp(settings):
    settings.INTEGRATIONS = "fake"
    providers.reset()

    try:
        assert isinstance(providers.messaging(), FakeMessaging)
        assert isinstance(providers.messaging(provider="INSTAGRAM"), FakeInstagramMessaging)
        assert providers.messaging() is providers.messaging(provider="WHATSAPP")
    finally:
        providers.reset()


def test_instagram_mock_blocks_unready_or_expired_replies_without_putting_them_in_the_outbox():
    unready = FakeInstagramMessaging(
        now=lambda: NOW,
        access_profile=professional_profile(InstagramMessagePermission.REVOKED),
    )
    expired = FakeInstagramMessaging(now=lambda: NOW)
    no_initiation = FakeInstagramMessaging(now=lambda: NOW)
    send = {"account_id": "ig-account", "recipient_id": "ig-user", "body": "Olá"}

    with pytest.raises(InstagramReplyRejected) as rejected:
        unready.send_text(
            **send, request_key=uuid.uuid4(), last_inbound_at=NOW - timedelta(hours=1)
        )
    assert rejected.value.code == "instagram_message_permission_revoked"
    with pytest.raises(InstagramReplyRejected) as rejected:
        expired.send_text(
            **send,
            request_key=uuid.uuid4(),
            last_inbound_at=NOW - timedelta(hours=24, microseconds=1),
        )
    assert rejected.value.code == "instagram_reply_window_expired"
    with pytest.raises(InstagramReplyRejected) as rejected:
        no_initiation.send_text(**send, request_key=uuid.uuid4(), last_inbound_at=None)
    assert rejected.value.code == "instagram_recipient_initiation_required"
    with pytest.raises(InstagramReplyRejected) as rejected:
        expired.send_template(
            **send,
            request_key=uuid.uuid4(),
            template_name="ignored",
            language="pt_PT",
            parameters=[],
        )
    assert rejected.value.code == "instagram_unsupported_action"

    assert unready.outbox == []
    assert expired.outbox == []


def test_instagram_mock_allows_the_inclusive_reply_boundary_once():
    messaging = FakeInstagramMessaging(now=lambda: NOW)

    sent = messaging.send_text(
        account_id="ig-account",
        recipient_id="ig-user",
        body="Olá",
        request_key=uuid.uuid4(),
        last_inbound_at=NOW - timedelta(hours=24),
    )

    assert sent.provider_message_id.startswith("fake.")
    assert messaging.outbox == [{"to": "ig-user", "body": "Olá"}]
