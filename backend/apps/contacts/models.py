from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.contrib.postgres.indexes import GinIndex
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from apps.core.crypto import EncryptedTextField, blind_index
from apps.core.models import BaseModel, UUIDModel

from .normalize import normalize_email, normalize_phone

ANONYMIZED_NAME = "Contacto anonimizado"


class LeadSource(models.TextChoices):
    LANDING_PAGE = "LANDING_PAGE", "Landing page"
    WEBSITE_FORM = "WEBSITE_FORM", "Formulário do site"
    META_LEAD_FORM = "META_LEAD_FORM", "Formulário Meta"
    WHATSAPP = "WHATSAPP", "WhatsApp"
    INSTAGRAM = "INSTAGRAM", "Instagram"
    MESSENGER = "MESSENGER", "Messenger"
    MANUAL = "MANUAL", "Manual"
    GT_IMPORT = "GT_IMPORT", "Importação GT"


class ContactManager(models.Manager):
    """Leaves the citizen card number in the database unless a query names it: every reading is
    audited (RNF-09). Where contacts are joined, defer `selectors.private_contact_fields`."""

    def get_queryset(self):
        return super().get_queryset().defer("citizen_card")


class Contact(BaseModel):
    """A person the clinic talks to (RF-01–RF-04). Erasure anonymizes; rows are never deleted."""

    display_name = models.CharField(max_length=200)
    phone = EncryptedTextField(null=True, blank=True)
    phone_index = models.CharField(max_length=64, null=True, blank=True, editable=False)
    email = EncryptedTextField(null=True, blank=True)
    email_index = models.CharField(max_length=64, null=True, blank=True, editable=False)
    citizen_card = EncryptedTextField(null=True, blank=True)
    address = EncryptedTextField(null=True, blank=True)
    source = models.CharField(max_length=20, choices=LeadSource.choices)
    campaign = models.ForeignKey(
        "campaigns.Campaign", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    first_request = models.ForeignKey(  # what they came with, if it was a form
        "campaigns.LeadSubmission",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    entered_at = models.DateTimeField(default=timezone.now)
    last_activity_at = models.DateTimeField(default=timezone.now)
    merged_into = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="merged_from"
    )
    archived_at = models.DateTimeField(null=True, blank=True)
    anonymized_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    version = models.PositiveIntegerField(default=1)

    objects = ContactManager()

    class Meta:
        base_manager_name = "objects"  # also for a contact reached through another record
        permissions = [("view_citizen_card", "Can see the Cartão de Cidadão number")]
        constraints = [
            models.CheckConstraint(
                name="contact_anonymized_has_no_personal_data",
                condition=Q(anonymized_at__isnull=True)
                | Q(
                    phone__isnull=True,
                    phone_index__isnull=True,
                    email__isnull=True,
                    email_index__isnull=True,
                    citizen_card__isnull=True,
                    address__isnull=True,
                    display_name=ANONYMIZED_NAME,
                ),
            ),
            models.CheckConstraint(
                name="contact_not_merged_into_itself", condition=~Q(merged_into=F("id"))
            ),
        ]
        indexes = [
            models.Index(fields=["phone_index"], name="contact_phone_index"),
            models.Index(fields=["email_index"], name="contact_email_index"),
            models.Index(
                fields=["last_activity_at"],
                name="contact_retention",
                condition=Q(anonymized_at__isnull=True),
            ),
            GinIndex(fields=["display_name"], name="contact_name_trgm", opclasses=["gin_trgm_ops"]),
        ]

    def __str__(self) -> str:
        return self.display_name

    def save(self, *args, **kwargs):
        # Normalized values and their blind indexes always match (data-model.md, 🔎). Services
        # validate input first; an invalid value here is a bug, so fail instead of dropping it.
        phone = normalize_phone(self.phone) if self.phone else None
        email = normalize_email(self.email) if self.email else None
        if self.phone and phone is None:
            raise ValueError("Contact phone is not a valid number.")
        if self.email and email is None:
            raise ValueError("Contact email is not a valid address.")
        self.phone, self.email = phone, email
        self.phone_index = blind_index(self.phone, purpose="phone") if self.phone else None
        self.email_index = blind_index(self.email, purpose="email") if self.email else None
        update_fields = kwargs.get("update_fields")
        if update_fields is not None:
            touched = set(update_fields)
            if "phone" in touched:
                touched.add("phone_index")
            if "email" in touched:
                touched.add("email_index")
            kwargs["update_fields"] = touched
        super().save(*args, **kwargs)

    def refresh_from_db(self, using=None, fields=None, **kwargs):
        # Django calls this when code reads a column that wasn't loaded.
        if fields and "citizen_card" in fields:
            raise ValueError("Only contacts.services.reveal_citizen_card reads the number.")
        super().refresh_from_db(using=using, fields=fields, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Contacts are never deleted; anonymize them (contacts.services).")


class ConsentRecord(UUIDModel):
    """Append-only proof of consent per purpose (RF-26, rgpd-tecnico.md §5)."""

    class Purpose(models.TextChoices):
        PRIVACY_TERMS = "PRIVACY_TERMS", "Termos de privacidade"
        MARKETING = "MARKETING", "Marketing"
        MESSAGING = "MESSAGING", "Mensagens da clínica"
        REMINDERS = "REMINDERS", "Lembretes de marcações"

    class Decision(models.TextChoices):
        GRANTED = "GRANTED", "Aceite"
        DECLINED = "DECLINED", "Recusado"
        WITHDRAWN = "WITHDRAWN", "Retirado"

    class Source(models.TextChoices):
        LANDING_PAGE = "LANDING_PAGE", "Landing page"
        WEBSITE_FORM = "WEBSITE_FORM", "Formulário do site"
        META_LEAD_FORM = "META_LEAD_FORM", "Formulário Meta"
        STAFF = "STAFF", "Equipa"

    contact = models.ForeignKey(
        Contact, null=True, blank=True, on_delete=models.PROTECT, related_name="consents"
    )
    lead_submission = models.ForeignKey(
        "campaigns.LeadSubmission",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="consents",
    )
    purpose = models.CharField(max_length=20, choices=Purpose.choices)
    decision = models.CharField(max_length=10, choices=Decision.choices)
    policy_version = models.CharField(max_length=20)
    source = models.CharField(max_length=20, choices=Source.choices)
    ip_address = EncryptedTextField(null=True, blank=True)
    user_agent = EncryptedTextField(null=True, blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    recorded_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.CheckConstraint(
                name="consent_names_contact_or_submission",
                condition=Q(contact__isnull=False) | Q(lead_submission__isnull=False),
            ),
        ]
        indexes = [
            models.Index(fields=["contact", "purpose", "-recorded_at"], name="consent_latest"),
        ]

    def __str__(self) -> str:
        return f"{self.purpose} {self.decision}"

    # A database trigger also refuses queryset updates and deletes (migration 0001).
    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError("Consent records are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Consent records are append-only.")


class DuplicateCandidate(UUIDModel):
    """A possible duplicate for staff to decide on; never merged automatically (RF-04)."""

    class Reason(models.TextChoices):
        PHONE = "PHONE", "Telefone"
        EMAIL = "EMAIL", "Email"
        NAME = "NAME", "Nome"
        CHANNEL_IDENTITY = "CHANNEL_IDENTITY", "Identidade de canal"

    class State(models.TextChoices):
        OPEN = "OPEN", "Por decidir"
        NOT_DUPLICATE = "NOT_DUPLICATE", "Não é duplicado"
        MERGED = "MERGED", "Fundido"

    contact_a = models.ForeignKey(Contact, on_delete=models.PROTECT, related_name="+")
    contact_b = models.ForeignKey(Contact, on_delete=models.PROTECT, related_name="+")
    reasons = ArrayField(models.CharField(max_length=20, choices=Reason.choices))
    state = models.CharField(max_length=15, choices=State.choices, default=State.OPEN)
    kept = models.ForeignKey(
        Contact, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    detected_at = models.DateTimeField(default=timezone.now)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                name="duplicate_pair_ordered", condition=Q(contact_a__lt=F("contact_b"))
            ),
            models.UniqueConstraint(fields=["contact_a", "contact_b"], name="duplicate_pair_once"),
            models.CheckConstraint(
                name="duplicate_merged_keeps_one_of_the_pair",
                condition=Q(state="MERGED", kept__isnull=False)
                & (Q(kept=F("contact_a")) | Q(kept=F("contact_b")))
                | ~Q(state="MERGED") & Q(kept__isnull=True),
            ),
        ]
        indexes = [
            models.Index(fields=["detected_at"], name="duplicate_open", condition=Q(state="OPEN")),
        ]

    def __str__(self) -> str:
        return f"{self.contact_a_id} ~ {self.contact_b_id}"
