from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.core.crypto import EncryptedTextField
from apps.core.models import BaseModel


class Campaign(BaseModel):
    """Where leads come from (RF-25, RF-27). An ad's budget and numbers stay on Meta (RF-28)."""

    class SourceSystem(models.TextChoices):
        LANDING_PAGE = "LANDING_PAGE", "Landing page"
        WEBSITE = "WEBSITE", "Site"
        META = "META", "Meta"

    source_system = models.CharField(max_length=15, choices=SourceSystem.choices)
    external_campaign_id = models.CharField(max_length=100, null=True, blank=True)
    utm_campaign = models.CharField(max_length=150, null=True, blank=True)
    label = models.CharField(max_length=200)
    is_active = models.BooleanField(default=True)
    lost_changes = models.JSONField(default=list, blank=True)  # those without Meta's answer

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["source_system", "external_campaign_id"],
                condition=Q(external_campaign_id__isnull=False),
                name="campaign_external_id_once",
            ),
            models.UniqueConstraint(
                fields=["source_system", "utm_campaign"],
                condition=Q(utm_campaign__isnull=False),
                name="campaign_utm_once",
            ),
        ]

    def __str__(self) -> str:
        return self.label


class AdCampaignRequest(BaseModel):
    """A new campaign that staff asked Meta for (RF-28), kept from before it is sent: the same
    request again must not make a second one. Its id is the key that the page chose."""

    asked = models.JSONField()
    campaign = models.OneToOneField(
        Campaign, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )

    def __str__(self) -> str:
        return str(self.id)


class LeadSubmission(BaseModel):
    """Every form or Meta lead, kept before and after it becomes a contact (RF-01, RF-18)."""

    class Source(models.TextChoices):
        LANDING_PAGE = "LANDING_PAGE", "Landing page"
        WEBSITE_FORM = "WEBSITE_FORM", "Formulário do site"
        META_LEAD_FORM = "META_LEAD_FORM", "Formulário Meta"

    class State(models.TextChoices):
        RECEIVED = "RECEIVED", "Recebida"
        PROCESSED = "PROCESSED", "Processada"
        NEEDS_REVIEW = "NEEDS_REVIEW", "Por rever"
        FAILED = "FAILED", "Falhou"

    source = models.CharField(max_length=20, choices=Source.choices)
    source_form = models.CharField(max_length=100, blank=True)
    idempotency_key = models.CharField(max_length=200)
    external_submission_id = models.CharField(max_length=100, null=True, blank=True)
    payload_hash = models.CharField(max_length=64)
    submitted_name = EncryptedTextField(null=True, blank=True)
    submitted_phone = EncryptedTextField(null=True, blank=True)
    submitted_email = EncryptedTextField(null=True, blank=True)
    submitted_service = models.ForeignKey(
        "journey.ClinicService", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    utm_source = models.CharField(max_length=150, null=True, blank=True)
    utm_medium = models.CharField(max_length=150, null=True, blank=True)
    utm_campaign = models.CharField(max_length=150, null=True, blank=True)
    utm_content = models.CharField(max_length=150, null=True, blank=True)
    utm_term = models.CharField(max_length=150, null=True, blank=True)
    campaign = models.ForeignKey(
        Campaign, null=True, blank=True, on_delete=models.PROTECT, related_name="submissions"
    )
    contact = models.ForeignKey(
        "contacts.Contact",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="lead_submissions",
    )
    state = models.CharField(max_length=15, choices=State.choices, default=State.RECEIVED)
    error_code = models.CharField(max_length=100, null=True, blank=True)
    attempts = models.PositiveIntegerField(default=0)
    received_at = models.DateTimeField(default=timezone.now)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["source", "idempotency_key"], name="lead_submission_key_once"
            ),
            models.UniqueConstraint(
                fields=["source", "external_submission_id"],
                condition=Q(external_submission_id__isnull=False),
                name="lead_submission_external_once",
            ),
            models.CheckConstraint(
                name="lead_submission_processed_has_contact",
                condition=~Q(state="PROCESSED") | Q(contact__isnull=False),
            ),
        ]
        indexes = [
            models.Index(
                fields=["received_at"], condition=~Q(state="PROCESSED"), name="lead_submission_open"
            ),
            models.Index(fields=["campaign", "received_at"], name="lead_submission_campaign"),
            models.Index(fields=["contact"], name="lead_submission_contact"),
        ]

    def __str__(self) -> str:
        return f"{self.source} · {self.state}"
