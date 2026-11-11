"""Google Calendar behind an interface (RF-08–RF-10, DEC-01). TEE-56 implements GoogleCalendar.

Rules every implementation keeps (R-PROVIDER-WRITES, R-ATTENDANCE, R-TIME):
- Writes are idempotent per `request_key`: retrying returns the same event, never a second one.
- Updates send the last known `etag`; a mismatch raises `ProviderConflict`, never overwrites.
- Instants are timezone-aware UTC. Attendee RSVPs are never exposed as attendance.
"""

import uuid
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Protocol

from .errors import ProviderConflict, ProviderNotFound


@dataclass(frozen=True)
class EventDraft:
    title: str
    starts_at: datetime
    ends_at: datetime
    time_zone: str = "Europe/Lisbon"
    description: str = ""


@dataclass(frozen=True)
class CalendarEvent:
    event_id: str
    etag: str
    title: str
    starts_at: datetime | None
    ends_at: datetime | None
    cancelled: bool = False
    description: str = ""
    recurring_event_id: str = ""
    is_recurring_series: bool = False


@dataclass(frozen=True)
class EventPage:
    events: list[CalendarEvent]
    next_sync_token: str
    full_sync: bool = False


def request_event_id(request_key: uuid.UUID) -> str:
    """Events the app creates use an ID derived from their request key, so a stored request
    claims its Google event before the provider responds."""
    return "elpes" + request_key.hex


def event_request_key(event_id: str) -> uuid.UUID | None:
    if not event_id.startswith("elpes"):
        return None
    try:
        return uuid.UUID(hex=event_id.removeprefix("elpes"))
    except ValueError:
        return None


class CalendarProvider(Protocol):
    def get_event(self, *, calendar_id: str, event_id: str) -> CalendarEvent: ...

    def find_event(self, *, calendar_id: str, request_key: uuid.UUID) -> CalendarEvent | None:
        """Recover a create attempt by its immutable idempotency identity."""
        ...

    def list_events(
        self, *, calendar_id: str, start: datetime, end: datetime
    ) -> list[CalendarEvent]: ...

    def sync_events(self, *, calendar_id: str, sync_token: str | None) -> EventPage:
        """Changes since `sync_token` (all events when None), for incremental sync."""
        ...

    def create_event(
        self, *, calendar_id: str, request_key: uuid.UUID, draft: EventDraft
    ) -> CalendarEvent: ...

    def update_event(
        self, *, calendar_id: str, event_id: str, etag: str, draft: EventDraft
    ) -> CalendarEvent: ...

    def cancel_event(self, *, calendar_id: str, event_id: str, etag: str) -> CalendarEvent: ...


class FakeCalendar:
    """In-memory CalendarProvider for development and tests. Never touches the network."""

    def __init__(self):
        self.events: dict[str, dict[str, CalendarEvent]] = {}
        self.by_request_key: dict[tuple[str, uuid.UUID], str] = {}
        self.changed_at: dict[tuple[str, str], int] = {}  # (calendar, event) -> last revision
        self.revision = 0
        self.generation = uuid.uuid4().hex

    def restore_event(self, *, calendar_id, request_key, event):
        self._etag()
        self.by_request_key[(calendar_id, request_key)] = event.event_id
        self._store(calendar_id, event)

    def _calendar(self, calendar_id: str) -> dict[str, CalendarEvent]:
        return self.events.setdefault(calendar_id, {})

    def find_event(self, *, calendar_id, request_key):
        event_id = self.by_request_key.get((calendar_id, request_key))
        return self._calendar(calendar_id).get(event_id) if event_id else None

    def get_event(self, *, calendar_id, event_id):
        event = self._calendar(calendar_id).get(event_id)
        if event is None:
            raise ProviderNotFound(event_id)
        return event

    def _etag(self) -> str:
        self.revision += 1
        return f"etag-{self.generation}-{self.revision}"

    def _store(self, calendar_id: str, event: CalendarEvent) -> CalendarEvent:
        self._calendar(calendar_id)[event.event_id] = event
        self.changed_at[(calendar_id, event.event_id)] = self.revision
        return event

    def _get(self, calendar_id: str, event_id: str, etag: str) -> CalendarEvent:
        event = self._calendar(calendar_id).get(event_id)
        if event is None:
            raise ProviderNotFound(event_id)
        if event.etag != etag:
            raise ProviderConflict(event_id)
        return event

    def list_events(self, *, calendar_id, start, end):
        return sorted(
            (
                event
                for event in self._calendar(calendar_id).values()
                if not event.cancelled and event.starts_at < end and event.ends_at > start
            ),
            key=lambda event: event.starts_at,
        )

    def sync_events(self, *, calendar_id, sync_token):
        prefix = f"sync-{self.generation}-"
        since = (
            int(sync_token.removeprefix(prefix))
            if sync_token and sync_token.startswith(prefix)
            else 0
        )
        changed = [
            event
            for event in self._calendar(calendar_id).values()
            if self.changed_at[(calendar_id, event.event_id)] > since
        ]
        return EventPage(changed, f"{prefix}{self.revision}")

    def create_event(self, *, calendar_id, request_key, draft):
        if (calendar_id, request_key) in self.by_request_key:
            return self._calendar(calendar_id)[self.by_request_key[(calendar_id, request_key)]]
        event = CalendarEvent(
            event_id=request_event_id(request_key),
            etag=self._etag(),
            title=draft.title,
            starts_at=draft.starts_at,
            ends_at=draft.ends_at,
            description=draft.description,
        )
        self.by_request_key[(calendar_id, request_key)] = event.event_id
        return self._store(calendar_id, event)

    def update_event(self, *, calendar_id, event_id, etag, draft):
        previous = self._get(calendar_id, event_id, etag)
        event = replace(
            previous,
            etag=self._etag(),
            title=draft.title,
            starts_at=draft.starts_at,
            ends_at=draft.ends_at,
            description=draft.description or previous.description,
        )
        return self._store(calendar_id, event)

    def cancel_event(self, *, calendar_id, event_id, etag):
        event = replace(self._get(calendar_id, event_id, etag), etag=self._etag(), cancelled=True)
        return self._store(calendar_id, event)
