"""Google Calendar REST adapter. Secrets are supplied server-side, never returned or logged.

Use a clinic-owned OAuth grant with calendar.events scope and offline access. Provider IDs
derive from the booking UUID, allowing recovery after an ambiguous insert response.
"""

import http.client
import json
import time
from dataclasses import replace
from datetime import UTC, datetime
from threading import Lock
from urllib.parse import quote, urlencode
from zoneinfo import ZoneInfo

from .calendar import CalendarEvent, EventPage, request_event_id
from .errors import (
    ProviderConflict,
    ProviderError,
    ProviderNotFound,
    ProviderRejected,
    ProviderUnavailable,
)


class CalendarAuthorizationRequired(ProviderRejected):
    code = "calendar_authorization_required"


class CalendarNotConfigured(ProviderError):
    code = "calendar_not_configured"


class _SyncExpired(ProviderError):
    pass


def _exchange(host, method, path, headers, body):
    # A fixed HTTPS host and no redirect following keep credentials on Google's origin.
    connection = http.client.HTTPSConnection(host, timeout=10)
    try:
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        payload = response.read()
        return response.status, json.loads(payload) if payload else {}
    except (OSError, http.client.HTTPException, ValueError) as error:
        raise ProviderUnavailable() from error
    finally:
        connection.close()


class GoogleCalendar:
    def __init__(self, *, client_id, client_secret, refresh_token):
        self.credentials = dict(
            client_id=client_id,
            client_secret=client_secret,
            refresh_token=refresh_token,
            grant_type="refresh_token",
        )
        self.access_token, self.expires_at = "", 0
        self.token_lock = Lock()

    def _token(self):
        if not all(self.credentials.values()):
            raise CalendarNotConfigured()
        with self.token_lock:
            if time.monotonic() >= self.expires_at:
                status, data = _exchange(
                    "oauth2.googleapis.com",
                    "POST",
                    "/token",
                    {"Content-Type": "application/x-www-form-urlencoded"},
                    urlencode(self.credentials).encode(),
                )
                if status >= 500 or status == 429:
                    raise ProviderUnavailable()
                if status != 200 or not isinstance(data, dict) or not data.get("access_token"):
                    raise CalendarAuthorizationRequired()
                self.access_token = data["access_token"]
                self.expires_at = time.monotonic() + max(0, int(data.get("expires_in", 3600)) - 60)
        return self.access_token

    def _request(self, method, path, *, data=None, etag=None):
        headers = {"Authorization": f"Bearer {self._token()}", "Content-Type": "application/json"}
        if etag is not None:
            headers["If-Match"] = etag
        status, body = _exchange(
            "www.googleapis.com",
            method,
            path,
            headers,
            json.dumps(data).encode() if data is not None else None,
        )
        if status == 403 and isinstance(body, dict):
            errors = body.get("error", {})
            reasons = errors.get("errors", []) if isinstance(errors, dict) else []
            if any(
                item.get("reason") in {"rateLimitExceeded", "userRateLimitExceeded"}
                for item in reasons
                if isinstance(item, dict)
            ):
                raise ProviderUnavailable()
        if status in {401, 403}:
            self.expires_at = 0
            raise CalendarAuthorizationRequired()
        if status in {409, 412}:
            raise ProviderConflict()
        if status == 410:
            raise _SyncExpired()
        if status == 404:
            raise ProviderNotFound()
        if status >= 500 or status == 429:
            raise ProviderUnavailable()
        if not 200 <= status < 300:
            raise ProviderRejected()
        if not isinstance(body, dict):
            raise ProviderUnavailable()
        return body

    def list_calendars(self):
        """Calendar List includes the caller's access role; read only accessible entries."""
        result = []
        page_token = None
        while True:
            query = {"maxResults": 250}
            if page_token:
                query["pageToken"] = page_token
            data = self._request("GET", "/calendar/v3/users/me/calendarList?" + urlencode(query))
            result.extend(data.get("items", []))
            page_token = data.get("nextPageToken")
            if not page_token:
                return result

    @staticmethod
    def _path(calendar_id, event_id=None):
        path = f"/calendar/v3/calendars/{quote(calendar_id, safe='')}/events"
        return path + (f"/{quote(event_id, safe='')}" if event_id else "")

    @staticmethod
    def _event(data):
        def instant(value):
            if "dateTime" in value:
                result = datetime.fromisoformat(value["dateTime"])
                if result.tzinfo is None:
                    result = result.replace(tzinfo=ZoneInfo(value["timeZone"]))
                return result.astimezone(UTC)
            return (
                datetime.fromisoformat(value["date"])
                .replace(tzinfo=ZoneInfo(value.get("timeZone", "Europe/Lisbon")))
                .astimezone(UTC)
            )

        try:
            cancelled = data.get("status") == "cancelled"
            return CalendarEvent(
                event_id=data["id"],
                etag=data.get("etag", ""),
                title=data.get("summary", "Evento Google"),
                cancelled=cancelled,
                starts_at=instant(data["start"]) if not cancelled else None,
                ends_at=instant(data["end"]) if not cancelled else None,
                recurring_event_id=data.get("recurringEventId", ""),
                is_recurring_series=bool(data.get("recurrence")),
            )
        except (KeyError, TypeError, ValueError) as error:
            raise ProviderUnavailable() from error

    def get_event(self, *, calendar_id, event_id):
        try:
            return self._event(self._request("GET", self._path(calendar_id, event_id)))
        except _SyncExpired:
            return CalendarEvent(event_id, "", "", None, None, cancelled=True)

    def find_event(self, *, calendar_id, request_key):
        try:
            return self.get_event(calendar_id=calendar_id, event_id=request_event_id(request_key))
        except ProviderNotFound:
            return None

    def _pages(self, calendar_id, parameters):
        events = []
        while True:
            data = self._request("GET", self._path(calendar_id) + "?" + urlencode(parameters))
            events.extend(self._event(item) for item in data.get("items", []))
            if not data.get("nextPageToken"):
                return EventPage(events, data.get("nextSyncToken", ""))
            parameters = {**parameters, "pageToken": data["nextPageToken"]}

    def list_events(self, *, calendar_id, start, end):
        return self._pages(
            calendar_id,
            {
                "timeMin": start.astimezone(UTC).isoformat(),
                "timeMax": end.astimezone(UTC).isoformat(),
                "singleEvents": "true",
                "timeZone": "Europe/Lisbon",
                "maxResults": 2500,
            },
        ).events

    def sync_events(self, *, calendar_id, sync_token):
        parameters = {"showDeleted": "true", "maxResults": 2500}
        try:
            page = self._pages(
                calendar_id, {**parameters, **({"syncToken": sync_token} if sync_token else {})}
            )
            return replace(page, full_sync=not sync_token)
        except _SyncExpired:
            return replace(self._pages(calendar_id, parameters), full_sync=True)

    @staticmethod
    def _body(draft):
        body = {
            "summary": draft.title,
            "start": {
                "dateTime": draft.starts_at.astimezone(UTC).isoformat(),
                "timeZone": draft.time_zone,
            },
            "end": {
                "dateTime": draft.ends_at.astimezone(UTC).isoformat(),
                "timeZone": draft.time_zone,
            },
        }
        if draft.description:
            body["description"] = draft.description
        return body

    def create_event(self, *, calendar_id, request_key, draft):
        existing = self.find_event(calendar_id=calendar_id, request_key=request_key)
        if existing is None:
            try:
                return self._event(
                    self._request(
                        "POST",
                        self._path(calendar_id),
                        data={**self._body(draft), "id": request_event_id(request_key)},
                    )
                )
            except ProviderConflict:
                existing = self.find_event(calendar_id=calendar_id, request_key=request_key)
        if (
            existing is None
            or existing.cancelled
            or existing.starts_at != draft.starts_at
            or existing.ends_at != draft.ends_at
        ):
            raise ProviderConflict()
        return existing

    def update_event(self, *, calendar_id, event_id, etag, draft):
        return self._event(
            self._request(
                "PATCH", self._path(calendar_id, event_id), etag=etag, data=self._body(draft)
            )
        )

    def cancel_event(self, *, calendar_id, event_id, etag):
        event = self.get_event(calendar_id=calendar_id, event_id=event_id)
        if not event.cancelled:
            self._request("DELETE", self._path(calendar_id, event_id), etag=etag)
        return replace(event, cancelled=True)
