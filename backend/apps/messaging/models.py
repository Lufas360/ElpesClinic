from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.core.crypto import EncryptedJSONField
from apps.core.models import BaseModel, UUIDModel


class Provider(models.TextChoices):
    WHATSAPP = "WHATSAPP", "WhatsApp"
    INSTAGRAM = "INSTAGRAM", "Instagram"
    MESSENGER = "MESSENGER", "Messenger"


class ChannelAccount(BaseModel):
    """The clinic's own WhatsApp number, Instagram account or Facebook page (RF-12).

    Credentials live in the environment, never here.
    """

    provider = models.CharField(max_length=10, choices=Provider.choices)
    external_account_id = models.CharField(max_length=100)
    label = models.CharField(max_length=120)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["provider", "external_account_id"], name="channel_account_once"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.provider} · {self.label}"


class ChannelIdentity(BaseModel):
    """A person on one channel account, linked to at most one contact at a time (TEE-8)."""

    class LinkState(models.TextChoices):
        UNLINKED = "UNLINKED", "Sem contacto"
        LINKED = "LINKED", "Ligado"
        NEEDS_REVIEW = "NEEDS_REVIEW", "Por rever"

    channel_account = models.ForeignKey(
        ChannelAccount, on_delete=models.PROTECT, related_name="identities"
    )
    external_identity_id = models.CharField(max_length=200)
    display_handle = models.CharField(max_length=200, blank=True)
    contact = models.ForeignKey(
        "contacts.Contact",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="channel_identities",
    )
    link_state = models.CharField(
        max_length=15, choices=LinkState.choices, default=LinkState.UNLINKED
    )
    linked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    linked_at = models.DateTimeField(null=True, blank=True)
    version = models.PositiveIntegerField(default=1)

    class Meta:
        verbose_name_plural = "channel identities"
        constraints = [
            models.UniqueConstraint(
                fields=["channel_account", "external_identity_id"], name="channel_identity_once"
            ),
            models.CheckConstraint(
                name="channel_identity_linked_has_contact",
                condition=Q(link_state="LINKED", contact__isnull=False)
                | (~Q(link_state="LINKED") & Q(contact__isnull=True)),
            ),
        ]
        indexes = [
            models.Index(fields=["contact"], name="channel_identity_contact"),
            models.Index(
                fields=["created_at"],
                condition=Q(link_state="NEEDS_REVIEW"),
                name="channel_identity_review",
            ),
        ]

    def __str__(self) -> str:
        return self.display_handle or self.external_identity_id


class Conversation(BaseModel):
    """The thread with one channel identity (RF-12). The contact is reached via the identity."""

    class State(models.TextChoices):
        OPEN = "OPEN", "Aberta"
        ARCHIVED = "ARCHIVED", "Arquivada"

    class WaitingOn(models.TextChoices):
        CLINIC = "CLINIC", "A clínica tem de responder"
        CONTACT = "CONTACT", "À espera do contacto"
        NONE = "NONE", "Nada pendente"

    channel_identity = models.OneToOneField(
        ChannelIdentity, on_delete=models.PROTECT, related_name="conversation"
    )
    external_thread_id = models.CharField(max_length=200, null=True, blank=True)
    state = models.CharField(max_length=10, choices=State.choices, default=State.OPEN)
    waiting_on = models.CharField(max_length=10, choices=WaitingOn.choices, default=WaitingOn.NONE)
    unread_count = models.PositiveIntegerField(default=0)
    unread_revision = models.PositiveBigIntegerField(default=0)
    assignment_version = models.PositiveBigIntegerField(default=1)
    last_message_at = models.DateTimeField(null=True, blank=True)
    last_inbound_at = models.DateTimeField(null=True, blank=True)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )

    class Meta:
        indexes = [
            models.Index(fields=["state", "-last_message_at"], name="conversation_inbox"),
            models.Index(
                fields=["-last_message_at"],
                condition=Q(unread_count__gt=0),
                name="conversation_unread",
            ),
            models.Index(fields=["assigned_to", "state"], name="conversation_assignee"),
        ]

    def __str__(self) -> str:
        return f"Conversation {self.id}"


class Message(BaseModel):
    """One message in or out (RF-12–RF-14)."""

    class Direction(models.TextChoices):
        INBOUND = "INBOUND", "Recebida"
        OUTBOUND = "OUTBOUND", "Enviada"

    class Kind(models.TextChoices):
        TEXT = "TEXT", "Texto"
        TEMPLATE = "TEMPLATE", "Modelo"
        MEDIA = "MEDIA", "Multimédia"
        INTERACTIVE_REPLY = "INTERACTIVE_REPLY", "Resposta rápida"
        UNSUPPORTED = "UNSUPPORTED", "Não suportada"

    class State(models.TextChoices):
        RECEIVED = "RECEIVED", "Recebida"
        PENDING = "PENDING", "A enviar"
        UNKNOWN = "UNKNOWN", "Resultado desconhecido"
        SENT = "SENT", "Enviada"
        DELIVERED = "DELIVERED", "Entregue"
        READ = "READ", "Lida"
        FAILED = "FAILED", "Falhou"

    class AppointmentReply(models.TextChoices):
        CONFIRMED = "CONFIRMED", "Confirmou"
        CHANGE_REQUEST = "CHANGE_REQUEST", "Pediu alteração"
        CANCEL_REQUEST = "CANCEL_REQUEST", "Pediu cancelamento"

    conversation = models.ForeignKey(
        Conversation, on_delete=models.PROTECT, related_name="messages"
    )
    channel_account = models.ForeignKey(ChannelAccount, on_delete=models.PROTECT, related_name="+")
    direction = models.CharField(max_length=10, choices=Direction.choices)
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.TEXT)
    body = models.TextField(blank=True)
    template_name = models.CharField(max_length=100, null=True, blank=True)
    template_payload = EncryptedJSONField(null=True, blank=True)
    media = models.JSONField(null=True, blank=True)
    state = models.CharField(max_length=10, choices=State.choices)
    provider_message_id = models.CharField(max_length=200, null=True, blank=True)
    client_request_key = models.UUIDField(null=True, blank=True)
    sent_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    appointment = models.ForeignKey(
        "scheduling.Appointment",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="messages",
    )
    appointment_reply = models.CharField(
        max_length=15, choices=AppointmentReply.choices, null=True, blank=True
    )
    error_code = models.CharField(max_length=100, null=True, blank=True)
    sent_at = models.DateTimeField(default=timezone.now)
    provider_confirmed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["channel_account", "provider_message_id"],
                condition=Q(provider_message_id__isnull=False),
                name="message_provider_id_once",
            ),
            models.UniqueConstraint(
                fields=["client_request_key"],
                condition=Q(client_request_key__isnull=False),
                name="message_request_key_once",
            ),
            models.CheckConstraint(
                name="message_inbound_is_received",
                condition=~Q(direction="INBOUND") | Q(state="RECEIVED"),
            ),
            models.CheckConstraint(
                name="message_outbound_has_request_key",
                condition=~Q(direction="OUTBOUND") | Q(client_request_key__isnull=False),
            ),
            models.CheckConstraint(
                name="message_reply_names_appointment",
                condition=Q(appointment_reply__isnull=True) | Q(appointment__isnull=False),
            ),
        ]
        indexes = [
            models.Index(fields=["conversation", "-sent_at"], name="message_thread"),
            models.Index(fields=["appointment"], name="message_appointment"),
            models.Index(fields=["sent_at"], condition=Q(state="FAILED"), name="message_failed"),
        ]

    def __str__(self) -> str:
        return f"{self.direction} {self.kind} {self.state}"


class MessageFollowUp(BaseModel):
    """Immutable source context for one task; the generic task stays in Journey."""

    class Reason(models.TextChoices):
        CHANGE_REQUEST = "CHANGE_REQUEST", "Pedido de alteração"
        CANCEL_REQUEST = "CANCEL_REQUEST", "Pedido de cancelamento"
        DELIVERY_FAILURE = "DELIVERY_FAILURE", "Falha de entrega"

    message = models.OneToOneField(
        Message, on_delete=models.PROTECT, related_name="follow_up_source"
    )
    task = models.OneToOneField(
        "journey.FollowUp", on_delete=models.PROTECT, related_name="message_source"
    )
    appointment = models.ForeignKey(
        "scheduling.Appointment", on_delete=models.PROTECT, related_name="+"
    )
    reason = models.CharField(max_length=16, choices=Reason.choices)


class NotificationFollowUp(BaseModel):
    """Durable failed-job source, including failures with no Message destination."""

    job = models.OneToOneField(
        "scheduling.NotificationJob", on_delete=models.PROTECT, related_name="follow_up_source"
    )
    task = models.OneToOneField(
        "journey.FollowUp",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="notification_source",
    )
    due_at = models.DateTimeField()
    error_code = models.CharField(max_length=100, null=True, blank=True)


class MessageEvent(UUIDModel):
    """A delivery status from the provider; may arrive before its message is matched."""

    class EventType(models.TextChoices):
        SENT = "SENT", "Enviada"
        DELIVERED = "DELIVERED", "Entregue"
        READ = "READ", "Lida"
        FAILED = "FAILED", "Falhou"

    channel_account = models.ForeignKey(ChannelAccount, on_delete=models.PROTECT, related_name="+")
    message = models.ForeignKey(
        Message, null=True, blank=True, on_delete=models.PROTECT, related_name="events"
    )
    provider_message_id = models.CharField(max_length=200, null=True, blank=True)
    event_key = models.CharField(max_length=200)
    event_type = models.CharField(max_length=10, choices=EventType.choices)
    error_code = models.CharField(max_length=100, null=True, blank=True)
    occurred_at = models.DateTimeField()
    received_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["channel_account", "event_key"], name="message_event_once"
            ),
        ]
        indexes = [
            models.Index(fields=["message", "occurred_at"], name="message_event_message"),
            models.Index(
                fields=["provider_message_id"],
                condition=Q(message__isnull=True),
                name="message_event_unmatched",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.event_type} {self.event_key}"


class WebhookDelivery(UUIDModel):
    """Inbox of signed provider calls so failures can be replayed (RNF-03, RNF-05).

    Only calls with a valid signature are stored (R-SECURITY). Payloads are purged 30 days after
    processing.
    """

    class Source(models.TextChoices):
        META_WHATSAPP = "META_WHATSAPP", "WhatsApp"
        META_INSTAGRAM = "META_INSTAGRAM", "Instagram"
        META_MESSENGER = "META_MESSENGER", "Messenger"
        META_LEADGEN = "META_LEADGEN", "Meta lead forms"
        GOOGLE_CALENDAR = "GOOGLE_CALENDAR", "Google Calendar"
        WEBSITE_FORM = "WEBSITE_FORM", "Formulário do site"

    class State(models.TextChoices):
        RECEIVED = "RECEIVED", "Recebida"
        PROCESSED = "PROCESSED", "Processada"
        FAILED = "FAILED", "Falhou"
        IGNORED = "IGNORED", "Ignorada"

    provider = models.CharField(max_length=20, choices=Source.choices)
    dedupe_key = models.CharField(max_length=255)
    payload = EncryptedJSONField(null=True, blank=True)
    state = models.CharField(max_length=10, choices=State.choices, default=State.RECEIVED)
    attempts = models.PositiveIntegerField(default=0)
    error_code = models.CharField(max_length=100, null=True, blank=True)
    received_at = models.DateTimeField(default=timezone.now)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name_plural = "webhook deliveries"
        constraints = [
            models.UniqueConstraint(fields=["provider", "dedupe_key"], name="webhook_once"),
        ]
        indexes = [
            models.Index(
                fields=["received_at"],
                condition=Q(state__in=["RECEIVED", "FAILED"]),
                name="webhook_pending",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.provider} {self.dedupe_key}"
