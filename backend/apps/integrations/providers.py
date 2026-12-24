"""The one place services get provider clients from (R-ARCH-LAYERS).

INTEGRATIONS=fake (development and tests) returns in-memory fakes; INTEGRATIONS=live returns the
real clients, which the feature issues implement. Production refuses fakes (settings.py).
"""

import threading
from functools import cache

from django.conf import settings

from .ads import AdsProvider, FakeAds
from .calendar import CalendarProvider, FakeCalendar
from .google_calendar import GoogleCalendar
from .meta import (
    FakeInstagramMessaging,
    FakeLeads,
    FakeMessaging,
    FakeMessengerMessaging,
    LeadsProvider,
    MessagingProvider,
)
from .meta_ads import MetaAds
from .meta_client import MetaMessaging


def _live(name: str):
    raise NotImplementedError(f"The live {name} client is not built yet.")


@cache
def calendar() -> CalendarProvider:
    if settings.INTEGRATIONS == "fake":
        if settings.APP_ENV == "development":
            from apps.core.dev import development_calendar

            return development_calendar()
        return FakeCalendar()
    return GoogleCalendar(
        client_id=settings.GOOGLE_CLIENT_ID,
        client_secret=settings.GOOGLE_CLIENT_SECRET,
        refresh_token=settings.GOOGLE_REFRESH_TOKEN,
    )


def calendar_for_connection(connection):
    """Use the owning staff member's encrypted grant; never cache it across users."""
    return GoogleCalendar(
        client_id=settings.GOOGLE_CLIENT_ID,
        client_secret=settings.GOOGLE_CLIENT_SECRET,
        refresh_token=connection.refresh_token,
    )


def messaging(provider: str | None = None) -> MessagingProvider:
    """Return a channel-specific fake or the configured live Meta adapter."""
    return _messaging(provider or "WHATSAPP")


@cache
def _messaging(provider: str) -> MessagingProvider:
    if settings.INTEGRATIONS != "fake":
        return MetaMessaging(
            access_token=settings.META_ACCESS_TOKEN,
            graph_version=settings.META_GRAPH_VERSION,
            page_id=settings.META_PAGE_ID,
            page_access_token=settings.META_PAGE_ACCESS_TOKEN,
        )
    if provider == "WHATSAPP":
        return FakeMessaging()
    if provider == "INSTAGRAM":
        return FakeInstagramMessaging()
    if provider == "MESSENGER":
        return FakeMessengerMessaging()
    raise ValueError(f"No messaging adapter is configured for {provider}.")


@cache
def leads() -> LeadsProvider:
    return FakeLeads() if settings.INTEGRATIONS == "fake" else _live("Meta lead forms (TEE-29)")


_first_ads = threading.Lock()


def ads() -> AdsProvider:
    """One for all: the stand-in keeps its campaigns, so two people who come first at the same time
    must not get one each."""
    with _first_ads:
        return _ads()


@cache
def _ads() -> AdsProvider:
    if settings.INTEGRATIONS == "fake":
        if settings.APP_ENV == "development":
            from apps.core.dev import development_ads

            return development_ads()
        return FakeAds()
    return MetaAds(
        access_token=settings.MARKETING_API_TOKEN,
        account_id=settings.META_AD_ACCOUNT_ID,
        version=settings.MARKETING_API_VERSION,
    )


def reset() -> None:
    """Forget cached clients (tests use this to start from empty fakes)."""
    for provider in (calendar, _messaging, leads, _ads):
        provider.cache_clear()
