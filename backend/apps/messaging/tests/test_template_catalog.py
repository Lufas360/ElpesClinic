"""Account-scoped simulated template approval, without provider or database writes."""

import pytest

from apps.core.errors import DomainError
from apps.messaging.models import ChannelAccount
from apps.messaging.services import validate_template


@pytest.fixture
def account():
    return ChannelAccount(provider="WHATSAPP", external_account_id="fictional-phone-id")


@pytest.fixture(autouse=True)
def catalog(settings):
    settings.INTEGRATIONS = "fake"
    settings.MESSAGING_MOCK_WHATSAPP_TEMPLATES = {
        "fictional-phone-id": {
            "fictional_booking": {
                "language": "pt_PT",
                "parameter_count": 2,
                "simulated_approval": True,
            }
        }
    }
    return settings.MESSAGING_MOCK_WHATSAPP_TEMPLATES


def validate(account, **overrides):
    return validate_template(
        account=account,
        **{
            "template_name": "fictional_booking",
            "language": "pt_PT",
            "parameters": ["24/09/2026", "10:00"],
            **overrides,
        },
    )


def test_configured_template_returns_an_immutable_copy(account):
    parameters = ["24/09/2026", "10:00"]
    result = validate(account, parameters=parameters)
    parameters[0] = "changed"
    assert result == ("24/09/2026", "10:00")


@pytest.mark.parametrize(
    "overrides",
    [
        {"template_name": "unknown"},
        {"language": "en_GB"},
        {"parameters": []},
        {"parameters": "not-a-list"},
        {"parameters": ["one", 2]},
        {"parameters": ["one", "   "]},
        {"parameters": ["one", "x" * 1025]},
        {"template_name": []},
        {"language": None},
    ],
)
def test_invalid_request_is_a_stable_domain_refusal(account, overrides):
    with pytest.raises(DomainError) as error:
        validate(account, **overrides)
    assert error.value.detail["code"] == "template_not_available"


@pytest.mark.parametrize(
    "definition",
    [
        None,
        [],
        {},
        {"language": "pt_PT", "parameter_count": True, "simulated_approval": True},
        {"language": "pt_PT", "parameter_count": 2, "simulated_approval": False},
        {"language": "pt_PT", "parameter_count": -1, "simulated_approval": True},
    ],
)
def test_invalid_configuration_fails_closed(account, catalog, definition):
    catalog[account.external_account_id]["fictional_booking"] = definition
    with pytest.raises(DomainError):
        validate(account)


@pytest.mark.parametrize("catalog_value", [{}, None, [], {"fictional-phone-id": []}])
def test_missing_or_malformed_catalog_has_no_fallback(account, settings, catalog_value):
    settings.MESSAGING_MOCK_WHATSAPP_TEMPLATES = catalog_value
    with pytest.raises(DomainError):
        validate(account)


@pytest.mark.parametrize(
    ("attribute", "value"),
    [
        ("external_account_id", "other-account"),
        ("provider", "INSTAGRAM"),
        ("provider", "MESSENGER"),
        ("is_active", False),
    ],
)
def test_approval_never_crosses_account_or_channel(account, attribute, value):
    setattr(account, attribute, value)
    with pytest.raises(DomainError):
        validate(account)


def test_mock_approval_is_not_usable_in_live_mode(account, settings):
    settings.INTEGRATIONS = "live"
    with pytest.raises(DomainError):
        validate(account)


def test_live_allowlist_is_explicit_and_account_scoped(account, settings):
    settings.INTEGRATIONS = "live"
    settings.MESSAGING_LIVE_WHATSAPP_TEMPLATES = {
        account.external_account_id: {
            "fictional_booking": {"language": "pt_PT", "parameter_count": 2, "enabled": True}
        }
    }
    assert validate(account) == ("24/09/2026", "10:00")
    account.external_account_id = "other-account"
    with pytest.raises(DomainError):
        validate(account)


@pytest.mark.parametrize("enabled", [False, None, 1, "true"])
def test_live_allowlist_requires_explicit_boolean_enablement(account, settings, enabled):
    settings.INTEGRATIONS = "live"
    settings.MESSAGING_LIVE_WHATSAPP_TEMPLATES = {
        account.external_account_id: {
            "fictional_booking": {"language": "pt_PT", "parameter_count": 2, "enabled": enabled}
        }
    }
    with pytest.raises(DomainError):
        validate(account)


@pytest.mark.parametrize(
    "value",
    [
        "not-json",
        "[]",
        "null",
        "123",
        '{"account":NaN}',
        '{"account":{"template":{"enabled":true,"language":"pt_PT",'
        '"parameter_count":2,"extra":1e999}}}',
        '{"account":{"template":{"parameter_count":2.0}}}',
        '{"account":{},"account":{}}',
        '{"account":{"template":{"enabled":false,"enabled":true}}}',
    ],
)
def test_invalid_live_catalog_environment_fails_startup_without_echoing_input(value):
    from apps.core.tests.test_settings import load_settings

    result = load_settings(MESSAGING_LIVE_WHATSAPP_TEMPLATES=value)
    assert result.returncode != 0 and "MESSAGING_LIVE_WHATSAPP_TEMPLATES" in result.stderr


def test_invalid_live_catalog_does_not_echo_its_contents():
    from apps.core.tests.test_settings import load_settings

    result = load_settings(MESSAGING_LIVE_WHATSAPP_TEMPLATES="FICTIONAL_PRIVATE_SENTINEL")
    assert result.returncode != 0 and "FICTIONAL_PRIVATE_SENTINEL" not in result.stderr


def test_zero_parameter_template_is_supported(account, catalog):
    catalog[account.external_account_id]["fictional_booking"]["parameter_count"] = 0
    assert validate(account, parameters=[]) == ()
