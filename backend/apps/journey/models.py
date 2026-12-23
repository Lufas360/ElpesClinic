from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.core.crypto import EncryptedTextField
from apps.core.models import BaseModel, UUIDModel


class JourneyStage(models.TextChoices):
    """The seven board columns, in order (RF-06)."""

    NOVO_CONTACTO = "NOVO_CONTACTO", "Novo contacto"
    PENDENCIA = "PENDENCIA", "Pendência"
    ACOMPANHAMENTO = "ACOMPANHAMENTO", "Acompanhamento"
    PRIMEIRA_CONSULTA_MARCADA = "PRIMEIRA_CONSULTA_MARCADA", "1ª consulta marcada"
    FALTOU = "FALTOU", "Faltou"
    REALIZADA = "REALIZADA", "Realizada"
    DESISTIU = "DESISTIU", "Desistiu"


class ClinicService(BaseModel):
    """A service a contact can be interested in or book (RF-03)."""

    code = models.SlugField(max_length=50, unique=True)
    label = models.CharField(max_length=120)
    is_active = models.BooleanField(default=True)

    def __str__(self) -> str:
        return self.label


class JourneyCard(BaseModel):
    """The one board card of a contact (RF-05). Created with the contact, in one transaction."""

    contact = models.OneToOneField(
        "contacts.Contact", on_delete=models.PROTECT, related_name="journey_card"
    )
    stage = models.CharField(
        max_length=30, choices=JourneyStage.choices, default=JourneyStage.NOVO_CONTACTO
    )
    stage_entered_at = models.DateTimeField(default=timezone.now)
    service_of_interest = models.ForeignKey(
        ClinicService, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    withdrawal_reason = models.TextField(blank=True)
    version = models.PositiveIntegerField(default=1)

    class Meta:
        indexes = [
            models.Index(fields=["stage", "stage_entered_at"], name="card_board"),
            models.Index(fields=["owner", "stage"], name="card_owner"),
        ]

    def __str__(self) -> str:
        return f"{self.contact_id} · {self.stage}"


class StageHistory(UUIDModel):
    """Append-only record of every stage change (RF-05, RF-22)."""

    class Source(models.TextChoices):
        MANUAL = "MANUAL", "Manual"
        LEAD_INTAKE = "LEAD_INTAKE", "Entrada de lead"
        ATTENDANCE = "ATTENDANCE", "Presença na consulta"
        IMPORT = "IMPORT", "Importação"
        MERGE = "MERGE", "Fusão de contactos"

    card = models.ForeignKey(JourneyCard, on_delete=models.PROTECT, related_name="history")
    card_version = models.PositiveIntegerField()
    from_stage = models.CharField(
        max_length=30, choices=JourneyStage.choices, null=True, blank=True
    )
    to_stage = models.CharField(max_length=30, choices=JourneyStage.choices)
    source = models.CharField(max_length=15, choices=Source.choices)
    appointment = models.ForeignKey(
        "scheduling.Appointment", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    reason = models.TextField(blank=True)
    occurred_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name_plural = "stage history"
        constraints = [
            models.UniqueConstraint(fields=["card", "card_version"], name="stage_history_version"),
            models.CheckConstraint(
                name="stage_history_attendance_names_appointment",
                condition=~Q(source="ATTENDANCE") | Q(appointment__isnull=False),
            ),
        ]
        indexes = [models.Index(fields=["card", "occurred_at"], name="stage_history_card")]

    def __str__(self) -> str:
        return f"{self.from_stage} → {self.to_stage}"

    # A database trigger also refuses queryset updates and deletes (migration 0001).
    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError("Stage history is append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Stage history is append-only.")


class FollowUp(BaseModel):
    """A task with a due date and an owner (RF-07)."""

    class WaitingOn(models.TextChoices):
        CLINIC = "CLINIC", "A clínica tem de responder"
        CONTACT = "CONTACT", "À espera do contacto"

    class State(models.TextChoices):
        OPEN = "OPEN", "Aberta"
        DONE = "DONE", "Concluída"
        CANCELLED = "CANCELLED", "Cancelada"

    contact = models.ForeignKey(
        "contacts.Contact", on_delete=models.PROTECT, related_name="follow_ups"
    )
    title = models.CharField(max_length=200)
    due_at = models.DateTimeField()
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    waiting_on = models.CharField(max_length=10, choices=WaitingOn.choices)
    state = models.CharField(max_length=10, choices=State.choices, default=State.OPEN)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    version = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [
            models.CheckConstraint(
                name="follow_up_completed_when_done",
                condition=Q(state="DONE", completed_at__isnull=False)
                | (~Q(state="DONE") & Q(completed_at__isnull=True)),
            ),
        ]
        indexes = [
            models.Index(fields=["due_at"], name="follow_up_overdue", condition=Q(state="OPEN")),
            models.Index(fields=["owner", "state", "due_at"], name="follow_up_owner"),
            models.Index(fields=["contact", "state"], name="follow_up_contact"),
        ]

    def __str__(self) -> str:
        return self.title


class Note(BaseModel):
    """A CRM note on a contact. Not a clinical record (R-SCOPE); the body is encrypted."""

    contact = models.ForeignKey("contacts.Contact", on_delete=models.PROTECT, related_name="notes")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    body = EncryptedTextField()

    class Meta:
        indexes = [models.Index(fields=["contact", "-created_at"], name="note_contact")]

    def __str__(self) -> str:
        return f"Note {self.id}"
