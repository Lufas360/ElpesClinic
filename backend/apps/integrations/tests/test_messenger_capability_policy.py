from datetime import UTC, datetime, timedelta

import pytest

from apps.integrations.meta import (
    MessengerAccessProfile,
    MessengerAction,
    MessengerAdditionalPermission,
    MessengerInbound,
    MessengerLoginRoute,
    MessengerMessagePermission,
    MessengerPageAvailability,
    MessengerReadinessReason,
    MessengerReplyDecision,
    MessengerReplyRequest,
    MessengerRoutePermission,
    MessengerValidationMode,
    evaluate_messenger_readiness,
    evaluate_messenger_reply,
)

NOW = datetime(2026, 9, 24, 9, 0, tzinfo=UTC)
PAGE_A = "page-fictional-a"
PARTICIPANT_A = "participant-fictional-a"


def ready_profile():
    return MessengerAccessProfile(
        page_availability=MessengerPageAvailability.SELECTED,
        message_permission=MessengerMessagePermission.GRANTED,
    )


def evaluate(*, inbounds, action=MessengerAction.TEXT_REPLY):
    return evaluate_messenger_reply(
        MessengerReplyRequest(
            readiness=evaluate_messenger_readiness(ready_profile()),
            page_id=PAGE_A,
            participant_id=PARTICIPANT_A,
            inbounds=inbounds,
            action=action,
            evaluated_at=NOW,
        )
    )


def test_case1_selected_page_with_message_permission_is_mock_only_ready():
    readiness = evaluate_messenger_readiness(ready_profile())

    assert readiness.text_inbound_available
    assert readiness.text_reply_available
    assert readiness.validation_mode is MessengerValidationMode.MOCK_ONLY
    assert readiness.reason is None


@pytest.mark.parametrize(
    ("profile", "reason"),
    [
        (
            MessengerAccessProfile(
                page_availability=MessengerPageAvailability.MISSING,
                message_permission=MessengerMessagePermission.GRANTED,
                additional_permissions=frozenset(MessengerAdditionalPermission),
            ),
            MessengerReadinessReason.PAGE_REQUIRED,
        ),
        (
            MessengerAccessProfile(
                page_availability=MessengerPageAvailability.SELECTED,
                message_permission=MessengerMessagePermission.MISSING,
                additional_permissions=frozenset(MessengerAdditionalPermission),
            ),
            MessengerReadinessReason.MESSAGE_PERMISSION_MISSING,
        ),
        (
            MessengerAccessProfile(
                page_availability=MessengerPageAvailability.SELECTED,
                message_permission=MessengerMessagePermission.REVOKED,
                additional_permissions=frozenset(MessengerAdditionalPermission),
            ),
            MessengerReadinessReason.MESSAGE_PERMISSION_REVOKED,
        ),
    ],
)
def test_case2_page_or_permission_failure_has_a_stable_reason(profile, reason):
    readiness = evaluate_messenger_readiness(profile)

    assert not readiness.text_inbound_available
    assert not readiness.text_reply_available
    assert readiness.validation_mode is MessengerValidationMode.MOCK_ONLY
    assert readiness.reason is reason


def test_case2_permission_for_another_login_route_cannot_make_the_selected_page_ready():
    readiness = evaluate_messenger_readiness(
        MessengerAccessProfile(
            page_availability=MessengerPageAvailability.SELECTED,
            message_permission=MessengerMessagePermission.GRANTED,
            selected_login_route=MessengerLoginRoute.FACEBOOK_LOGIN,
            route_permissions=(
                MessengerRoutePermission(
                    MessengerLoginRoute.BUSINESS_LOGIN, MessengerMessagePermission.GRANTED
                ),
            ),
        )
    )

    assert readiness.reason is MessengerReadinessReason.MESSAGE_PERMISSION_MISSING


def test_case3_only_the_selected_page_and_participant_inbound_can_open_the_reply_window():
    other_page_or_participant = [
        MessengerInbound("page-fictional-b", PARTICIPANT_A, NOW - timedelta(hours=1)),
        MessengerInbound(PAGE_A, "participant-fictional-b", NOW - timedelta(hours=1)),
    ]
    no_initiation = evaluate(inbounds=other_page_or_participant)
    at_boundary = evaluate(
        inbounds=[MessengerInbound(PAGE_A, PARTICIPANT_A, NOW - timedelta(hours=24))]
    )
    expired = evaluate(
        inbounds=[
            MessengerInbound(PAGE_A, PARTICIPANT_A, NOW - timedelta(hours=24, microseconds=1))
        ]
    )

    assert no_initiation.decision is MessengerReplyDecision.RECIPIENT_INITIATION_REQUIRED
    assert no_initiation.connection_available
    assert at_boundary.decision is MessengerReplyDecision.ALLOWED
    assert expired.decision is MessengerReplyDecision.REPLY_WINDOW_EXPIRED


def test_case4_unsupported_action_keeps_an_otherwise_ready_page_available():
    evaluation = evaluate(
        inbounds=[MessengerInbound(PAGE_A, PARTICIPANT_A, NOW - timedelta(hours=1))],
        action=MessengerAction.MEDIA_REPLY,
    )

    assert evaluation.decision is MessengerReplyDecision.UNSUPPORTED_ACTION
    assert evaluation.connection_available
    assert evaluation.readiness_reason is None
