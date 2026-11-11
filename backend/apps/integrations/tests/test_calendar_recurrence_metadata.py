import pytest

from apps.integrations.google_calendar import GoogleCalendar


@pytest.mark.parametrize(
    "extra,series_id,is_master",
    [
        ({}, "", False),
        ({"recurringEventId": "fictional-series"}, "fictional-series", False),
        ({"recurrence": ["RRULE:FREQ=WEEKLY"]}, "", True),
        ({"status": "cancelled"}, "", False),
    ],
)
def test_google_events_preserve_recurrence_identity(extra, series_id, is_master):
    event = GoogleCalendar._event(
        {
            "id": "fictional-event",
            "etag": "fictional-version",
            "start": {"dateTime": "2026-09-25T09:00:00Z"},
            "end": {"dateTime": "2026-09-25T09:30:00Z"},
            **extra,
        }
    )
    assert event.recurring_event_id == series_id
    assert event.is_recurring_series is is_master
