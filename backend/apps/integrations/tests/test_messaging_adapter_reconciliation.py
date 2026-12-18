"""The merged live client and channel-specific fakes must coexist without network access."""

from datetime import UTC, datetime

import pytest

from apps.integrations import providers
from apps.integrations.meta_client import MetaMessaging

NOW = datetime(2026, 9, 24, 10, tzinfo=UTC)


@pytest.mark.parametrize(
    "provider,object_name", [("INSTAGRAM", "instagram"), ("MESSENGER", "page")]
)
@pytest.mark.parametrize("mode", ["fake", "live"])
def test_selected_channel_parses_inbound_without_shadowing_other_mode(
    settings, time_machine, provider, object_name, mode
):
    settings.INTEGRATIONS = mode
    time_machine.move_to(NOW, tick=False)
    providers.reset()
    try:
        adapter = providers.messaging(provider)
        events = adapter.parse_webhook(
            {
                "object": object_name,
                "entry": [
                    {
                        "id": "fictional-account",
                        "messaging": [
                            {
                                "sender": {"id": "fictional-participant"},
                                "recipient": {"id": "fictional-account"},
                                "timestamp": int(NOW.timestamp() * 1000),
                                "message": {"mid": "fictional-message", "text": "Teste fictício."},
                            }
                        ],
                    }
                ],
            },
            provider=provider,
        )
        assert len(events) == 1
        assert (events[0].account_id, events[0].sender_id, events[0].body) == (
            "fictional-account",
            "fictional-participant",
            "Teste fictício.",
        )
    finally:
        providers.reset()


@pytest.mark.parametrize(
    "provider,object_name", [("INSTAGRAM", "instagram"), ("MESSENGER", "page")]
)
def test_live_delivery_parser_does_not_resolve_to_text_only_mock(provider, object_name):
    adapter = MetaMessaging(access_token="", graph_version="v22.0")
    events = adapter.parse_webhook(
        {
            "object": object_name,
            "entry": [
                {
                    "id": "fictional-account",
                    "messaging": [
                        {
                            "sender": {"id": "fictional-participant"},
                            "recipient": {"id": "fictional-account"},
                            "delivery": {
                                "mids": ["fictional-message"],
                                "watermark": int(NOW.timestamp() * 1000),
                            },
                        }
                    ],
                }
            ],
        },
        provider=provider,
    )
    assert len(events) == 1
    assert (events[0].provider_message_id, events[0].event_type) == (
        "fictional-message",
        "DELIVERED",
    )
