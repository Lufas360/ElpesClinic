from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from apps.core.crypto import EncryptedJSONField, EncryptedTextField
from apps.core.models import BaseModel, UUIDModel

LISBON = "Europe/Lisbon"


class Calendar(BaseModel):
    """A Google Calendar the dashboard shows and books into (RF-08, DEC-01)."""

    google_calendar_id = models.CharField(max_length=255, unique=True)
    label = models.CharField(max_length=120)
    time_zone = models.CharField(max_length=64, default=LISBON)
    is_active = models.BooleanField(default=True)
    sync_token = models.TextField(null=True, blank=True)
    last_synced_at = models.DateTimeField(null=True, blank=True)

    def __str__(self) -> str:
        return self.label


class AppointmentState(models.TextChoices):
    """RF-11. Never derived from a Google RSVP (R-ATTENDANCE)."""

    CONFIRMED = "CONFIRMED", "Confirmado"
    CANCELLED = "CANCELLED", "Cancelado"
    ATTENDED = "ATTENDED", "Compareceu"
    NO_SHOW = "NO_SHOW", "Não compareceu"
    EXPIRED = "EXPIRED", "Expirado"


class SyncState(models.TextChoices):
    PENDING = "PENDING", "A sincronizar"
    SYNCED = "SYNCED", "Sincronizado"
    FAILED = "FAILED", "Falhou"
    CONFLICT = "CONFLICT", "Conflito"


class Appointment(BaseModel):
    """An appointment made through the dashboard and mirrored to Google (RF-09–RF-11)."""

    calendar = models.ForeignKey(
        Calendar, null=True, blank=True, on_delete=models.PROTECT, related_name="appointments"
    )
    personal_connection = models.ForeignKey(
        "accounts.GoogleCalendarConnection",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="appointments",
    )
    google_subject_at_booking = EncryptedTextField(null=True, blank=True)
    personal_google_calendar_id = EncryptedTextField(null=True, blank=True)
    contact = models.ForeignKey(
        "contacts.Contact", on_delete=models.PROTECT, related_name="appointments"
    )
    service = models.ForeignKey(
        "journey.ClinicService", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    state = models.CharField(
        max_length=10, choices=AppointmentState.choices, default=AppointmentState.CONFIRMED
    )
    is_first_consultation = models.BooleanField(default=False)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    time_zone = models.CharField(max_length=64, default=LISBON)
    client_request_key = models.UUIDField(unique=True)
    google_event_id = models.CharField(max_length=255, null=True, blank=True)
    google_recurring_event_id = models.CharField(max_length=255, null=True, blank=True)
    personal_event_key = models.CharField(max_length=64, null=True, blank=True, unique=True)
    google_etag = models.CharField(max_length=100, null=True, blank=True)
    sync_state = models.CharField(
        max_length=10, choices=SyncState.choices, default=SyncState.PENDING
    )
    sync_error = models.CharField(max_length=100, null=True, blank=True)
    last_synced_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    version = models.PositiveIntegerField(default=1)
    pending_change = EncryptedJSONField(null=True, blank=True)
    booking_contact_name = EncryptedTextField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                name="appointment_ends_after_start", condition=Q(ends_at__gt=F("starts_at"))
            ),
            models.UniqueConstraint(
                fields=["calendar", "google_event_id"],
                condition=Q(google_event_id__isnull=False),
                name="appointment_google_event_once",
            ),
            models.CheckConstraint(
                name="appointment_exactly_one_calendar_owner",
                condition=(
                    Q(
                        calendar__isnull=False,
                        personal_connection__isnull=True,
                        google_subject_at_booking__isnull=True,
                        personal_google_calendar_id__isnull=True,
                    )
                    | Q(
                        calendar__isnull=True,
                        personal_connection__isnull=False,
                        google_subject_at_booking__isnull=False,
                        personal_google_calendar_id__isnull=False,
                    )
                ),
            ),
            models.UniqueConstraint(
                fields=["contact"],
                condition=Q(is_first_consultation=True) & ~Q(state="CANCELLED"),
                name="appointment_one_first_consultation",
            ),
            models.CheckConstraint(
                name="appointment_synced_has_event",
                condition=~Q(sync_state="SYNCED") | Q(google_event_id__isnull=False),
            ),
        ]
        indexes = [
            models.Index(
                fields=["calendar", "starts_at"], include=["ends_at"], name="appointment_agenda"
            ),
            models.Index(
                fields=["personal_connection", "starts_at"],
                include=["ends_at"],
                name="appointment_personal_agenda",
            ),
            models.Index(fields=["contact", "starts_at"], name="appointment_contact"),
            models.Index(
                fields=["updated_at"],
                condition=~Q(sync_state="SYNCED"),
                name="appointment_unsynced",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.starts_at:%Y-%m-%d %H:%M} · {self.state}"


class AppointmentHistory(UUIDModel):
    """Append-only snapshot after every change (RF-10, RF-22)."""

    class EventType(models.TextChoices):
        CREATED = "CREATED", "Criada"
        RESCHEDULED = "RESCHEDULED", "Reagendada"
        CANCELLED = "CANCELLED", "Cancelada"
        ATTENDANCE_RECORDED = "ATTENDANCE_RECORDED", "Presença registada"
        EXPIRED = "EXPIRED", "Expirada"
        UPDATED_FROM_GOOGLE = "UPDATED_FROM_GOOGLE", "Alterada no Google"
        EXPORTED_TO_GOOGLE = "EXPORTED_TO_GOOGLE", "Exportada para Google"

    appointment = models.ForeignKey(Appointment, on_delete=models.PROTECT, related_name="history")
    appointment_version = models.PositiveIntegerField()
    event_type = models.CharField(max_length=20, choices=EventType.choices)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    state = models.CharField(max_length=10, choices=AppointmentState.choices)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    reason = models.TextField(blank=True)
    occurred_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name_plural = "appointment history"
        constraints = [
            models.UniqueConstraint(
                fields=["appointment", "appointment_version"], name="appointment_history_version"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.event_type} v{self.appointment_version}"

    # A database trigger also refuses queryset updates and deletes (migration 0001).
    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError("Appointment history is append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Appointment history is append-only.")


class NotificationJob(BaseModel):
    """A confirmation or reminder planned for one appointment version (RF-13, RF-15, RNF-04)."""

    class Kind(models.TextChoices):
        CONFIRMATION = "CONFIRMATION", "Confirmação"
        REMINDER_48H = "REMINDER_48H", "Lembrete 48 h"  # disabled until DEC-02
        REMINDER_24H = "REMINDER_24H", "Lembrete 24 h"  # disabled until DEC-02

    class State(models.TextChoices):
        SCHEDULED = "SCHEDULED", "Agendado"
        SENDING = "SENDING", "Envio em curso"
        UNKNOWN = "UNKNOWN", "Resultado desconhecido"
        SENT = "SENT", "Enviado"
        CANCELLED = "CANCELLED", "Cancelado"
        SUPERSEDED = "SUPERSEDED", "Substituído"
        FAILED = "FAILED", "Falhou"

    appointment = models.ForeignKey(
        Appointment, on_delete=models.PROTECT, related_name="notification_jobs"
    )
    appointment_version = models.PositiveIntegerField()
    kind = models.CharField(max_length=15, choices=Kind.choices)
    channel_identity = models.ForeignKey(
        "messaging.ChannelIdentity",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    due_at = models.DateTimeField()
    state = models.CharField(max_length=10, choices=State.choices, default=State.SCHEDULED)
    message = models.OneToOneField(
        "messaging.Message", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    attempts = models.PositiveIntegerField(default=0)
    error_code = models.CharField(max_length=100, null=True, blank=True)
    dispatched_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["appointment", "kind", "appointment_version"], name="notification_once"
            ),
            models.UniqueConstraint(
                fields=["appointment", "kind"],
                condition=Q(state="SCHEDULED"),
                name="notification_one_scheduled",
            ),
        ]
        indexes = [
            models.Index(fields=["due_at"], condition=Q(state="SCHEDULED"), name="notification_due")
        ]

    def __str__(self) -> str:
        return f"{self.kind} · {self.state}"
