from datetime import UTC, datetime

import pytest

from apps.messaging.reminder_policy import decide_reminder


def instant(value):
    return datetime.fromisoformat(value).replace(tzinfo=UTC)


@pytest.mark.parametrize(
    ("start", "booked", "outcome", "due"),
    [
        ("2026-09-26T12:00:00", "2026-09-24T09:00:00", "SCHEDULED", "2026-09-25T12:00:00"),
        ("2026-09-26T12:00:00", "2026-09-25T12:00:00", "EXCLUDED", None),
        ("2026-09-26T12:00:00", "2026-09-25T13:00:00", "EXCLUDED", None),
        ("2026-09-26T12:00:00", "2026-09-25T11:59:59", "SCHEDULED", "2026-09-25T12:00:00"),
        ("2026-03-30T00:30:00", "2026-03-27T09:00:00", "REVIEW", None),
        ("2026-10-26T01:30:00", "2026-10-23T09:00:00", "REVIEW", None),
        ("2026-03-30T11:00:00", "2026-03-27T09:00:00", "SCHEDULED", "2026-03-29T11:00:00"),
        ("2026-03-29T11:00:00", "2026-03-28T11:30:00", "EXCLUDED", None),
        ("2026-10-25T12:00:00", "2026-10-23T09:00:00", "SCHEDULED", "2026-10-24T11:00:00"),
        ("2026-10-25T12:00:00", "2026-10-24T11:30:00", "EXCLUDED", None),
    ],
)
def test_reminder_decision(start, booked, outcome, due):
    result = decide_reminder(starts_at=instant(start), booked_at=instant(booked))
    assert result.outcome == outcome
    assert result.due_at == (instant(due) if due else None)


def test_naive_timestamps_are_rejected():
    with pytest.raises(ValueError):
        decide_reminder(starts_at=datetime(2026, 9, 26), booked_at=instant("2026-09-24T09:00:00"))
