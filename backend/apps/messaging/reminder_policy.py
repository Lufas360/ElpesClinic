"""Pure policy for the clinic's single Lisbon-time booking reminder."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

LISBON = ZoneInfo("Europe/Lisbon")


def review_is_obsolete(job) -> bool:
    """An old review is retained as history but must not generate new work."""
    return job.error_code == "reminder_schedule_review" and (
        job.appointment_version != job.appointment.version or job.appointment.state != "CONFIRMED"
    )


@dataclass(frozen=True)
class ReminderDecision:
    outcome: Literal["SCHEDULED", "EXCLUDED", "REVIEW"]
    due_at: datetime | None = None


def decide_reminder(*, starts_at: datetime, booked_at: datetime) -> ReminderDecision:
    """Use booking success as reference; ambiguous local targets require staff review."""
    if starts_at.utcoffset() is None or booked_at.utcoffset() is None:
        raise ValueError("Reminder timestamps must be timezone-aware")
    start = starts_at.astimezone(UTC)
    booked = booked_at.astimezone(UTC)
    if start - booked <= timedelta(hours=24):
        return ReminderDecision("EXCLUDED")
    local = start.astimezone(LISBON)
    target = local.replace(tzinfo=None) - timedelta(days=1)
    candidates = set()
    for fold in (0, 1):
        candidate = target.replace(tzinfo=LISBON, fold=fold).astimezone(UTC)
        if candidate.astimezone(LISBON).replace(tzinfo=None) == target:
            candidates.add(candidate)
    if len(candidates) != 1:
        return ReminderDecision("REVIEW")
    due = candidates.pop()
    if due <= booked:
        return ReminderDecision("EXCLUDED")
    return ReminderDecision("SCHEDULED", due)
