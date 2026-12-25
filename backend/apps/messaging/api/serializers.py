from django.utils import timezone
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.core.api.serializers import VersionedSerializer
from apps.journey.models import FollowUp
from apps.messaging.models import ChannelIdentity, Conversation, Message, MessageFollowUp, Provider
from apps.scheduling.models import NotificationJob

PREVIEW_LENGTH = 120
UNNAMED = "Contacto sem nome"
PLACEHOLDERS = {
    Message.Kind.UNSUPPORTED: "Mensagem não suportada",
    Message.Kind.MEDIA: "Multimédia",
}


def message_text(kind: str, body: str) -> str:
    """What staff see for a message: unsupported content never shows its raw metadata."""
    if kind == Message.Kind.UNSUPPORTED or not body:
        return PLACEHOLDERS.get(kind, body)
    return body


class LastMessageSerializer(serializers.Serializer):
    preview = serializers.CharField(help_text=f"At most {PREVIEW_LENGTH} characters.")
    direction = serializers.ChoiceField(choices=Message.Direction.choices)
    state = serializers.ChoiceField(choices=Message.State.choices)


class ConversationSerializer(serializers.ModelSerializer):
    channel_identity = serializers.UUIDField(source="channel_identity_id", read_only=True)
    identity_version = serializers.IntegerField(source="channel_identity.version", read_only=True)
    provider = serializers.CharField(source="channel_identity.channel_account.provider")
    handle = serializers.CharField(source="channel_identity.display_handle")
    display_name = serializers.SerializerMethodField(
        help_text="Linked contact's name, else the provider name, else a safe fallback."
    )
    last_message = serializers.SerializerMethodField()
    contact = serializers.UUIDField(source="channel_identity.contact_id", allow_null=True)
    contact_name = serializers.CharField(
        source="channel_identity.contact.display_name", default=None
    )
    link_state = serializers.CharField(source="channel_identity.link_state")

    class Meta:
        model = Conversation
        fields = [
            "id",
            "channel_identity",
            "identity_version",
            "provider",
            "handle",
            "display_name",
            "contact",
            "contact_name",
            "link_state",
            "state",
            "waiting_on",
            "unread_count",
            "unread_revision",
            "assignment_version",
            "last_message_at",
            "last_inbound_at",
            "assigned_to",
            "last_message",
        ]
        read_only_fields = fields

    def get_display_name(self, conversation) -> str:
        identity = conversation.channel_identity
        if identity.contact_id:
            return identity.contact.display_name
        return identity.display_handle or UNNAMED

    @extend_schema_field(LastMessageSerializer(allow_null=True))
    def get_last_message(self, conversation):
        kind = getattr(conversation, "last_kind", None)
        if kind is None:  # no messages yet, or not loaded through the inbox selectors
            return None
        return {
            "preview": message_text(kind, conversation.last_body)[:PREVIEW_LENGTH],
            "direction": conversation.last_direction,
            "state": conversation.last_state,
        }


class MessageFollowUpSerializer(serializers.Serializer):
    task = serializers.UUIDField(source="task_id")
    state = serializers.ChoiceField(source="task.state", choices=FollowUp.State.choices)
    owner = serializers.UUIDField(source="task.owner_id")
    due_at = serializers.DateTimeField(source="task.due_at")
    appointment = serializers.UUIDField(source="appointment_id")
    reason = serializers.ChoiceField(choices=MessageFollowUp.Reason.choices)


class MessageSerializer(serializers.ModelSerializer):
    body = serializers.SerializerMethodField()
    media_type = serializers.SerializerMethodField()
    follow_up = serializers.SerializerMethodField()

    class Meta:
        model = Message
        fields = [
            "id",
            "direction",
            "kind",
            "body",
            "media_type",
            "template_name",
            "state",
            "sent_at",
            "sent_by",
            "appointment",
            "appointment_reply",
            "follow_up",
            "error_code",
        ]
        read_only_fields = fields

    def get_body(self, message) -> str:
        return message_text(message.kind, message.body)

    def get_media_type(self, message) -> str | None:
        return (message.media or {}).get("type")

    @extend_schema_field(MessageFollowUpSerializer(allow_null=True))
    def get_follow_up(self, message):
        if message._state.adding:
            return None
        source = getattr(message, "follow_up_source", None)
        return MessageFollowUpSerializer(source).data if source else None


class UnreadSerializer(serializers.Serializer):
    conversations = serializers.IntegerField()


ATTENTION_REASONS = [
    "REMINDER_REVIEW_OBSOLETE",
    "REMINDER_SCHEDULE_REVIEW",
    "REMINDER_REVIEW_OWNER_UNAVAILABLE",
    "REMINDER_REVIEW_CONTACT_UNAVAILABLE",
    "UNKNOWN_OUTCOME",
    "DELIVERY_FAILED",
    "DELIVERY_RESOLVED",
    "FOLLOW_UP_PENDING",
    "OWNER_UNAVAILABLE",
    "CONTACT_UNAVAILABLE",
    "NO_DESTINATION",
    "TEMPLATE_UNAVAILABLE",
]


class NotificationAttentionSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    appointment = serializers.UUIDField(source="appointment_id")
    contact_name = serializers.CharField(source="appointment.contact.display_name")
    starts_at = serializers.DateTimeField(source="appointment.starts_at")
    state = serializers.ChoiceField(choices=NotificationJob.State.choices)
    task = serializers.UUIDField(source="follow_up_source.task_id", default=None, allow_null=True)
    task_state = serializers.ChoiceField(
        source="follow_up_source.task.state",
        choices=FollowUp.State.choices,
        default=None,
        allow_null=True,
    )
    owner = serializers.UUIDField(
        source="follow_up_source.task.owner_id", default=None, allow_null=True
    )
    owner_active = serializers.BooleanField(
        source="follow_up_source.task.owner.is_active", default=False
    )
    due_at = serializers.DateTimeField(source="attention_due_at", allow_null=True)
    mine = serializers.BooleanField(source="attention_mine")
    can_recheck = serializers.SerializerMethodField()
    reason = serializers.SerializerMethodField()

    def get_can_recheck(self, job) -> bool:
        from apps.messaging.reminder_policy import review_is_obsolete

        source = getattr(job, "follow_up_source", None)
        return bool(
            not review_is_obsolete(job)
            and job.state != "UNKNOWN"
            and not (source and source.task_id)
            and (job.state == "FAILED" or source)
        )

    @extend_schema_field(serializers.ChoiceField(choices=ATTENTION_REASONS))
    def get_reason(self, job):
        from apps.messaging.reminder_policy import review_is_obsolete

        source = getattr(job, "follow_up_source", None)
        if job.state == "UNKNOWN":
            return "UNKNOWN_OUTCOME"
        if job.error_code == "reminder_schedule_review":
            if review_is_obsolete(job):
                return "REMINDER_REVIEW_OBSOLETE"
            if source and source.task_id and not source.task.owner.is_active:
                return "REMINDER_REVIEW_OWNER_UNAVAILABLE"
            if source and source.error_code in {"owner_unavailable", "contact_unavailable"}:
                return f"REMINDER_REVIEW_{source.error_code.upper()}"
            return "REMINDER_SCHEDULE_REVIEW"
        if source and source.task_id:
            if not source.task.owner.is_active:
                return "OWNER_UNAVAILABLE"
            return "DELIVERY_RESOLVED" if job.state == "SENT" else "DELIVERY_FAILED"
        if source and source.error_code in {"owner_unavailable", "contact_unavailable"}:
            return source.error_code.upper()
        if job.error_code in {
            "notification_identity_missing",
            "notification_identity_ambiguous",
            "notification_destination_unavailable",
        }:
            return "NO_DESTINATION"
        if job.error_code == "template_not_available":
            return "TEMPLATE_UNAVAILABLE"
        return "FOLLOW_UP_PENDING"


class NotificationAttentionPageSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = NotificationAttentionSerializer(many=True)
    team_count = serializers.IntegerField()
    mine_count = serializers.IntegerField()


class NotificationAttentionQuerySerializer(serializers.Serializer):
    scope = serializers.ChoiceField(choices=["TEAM", "MINE"], default="TEAM")


class NotificationRecheckSerializer(serializers.Serializer):
    def validate(self, attrs):
        if self.initial_data:
            raise serializers.ValidationError("Esta ação não aceita alterações de dados.")
        return attrs


class InboxQuerySerializer(serializers.Serializer):
    state = serializers.ChoiceField(choices=Conversation.State.choices, default="OPEN")
    provider = serializers.ChoiceField(choices=Provider.choices, required=False)
    unread_only = serializers.BooleanField(default=False)
    first = serializers.UUIDField(
        required=False, help_text="One that a link asked for: leads the list whatever the filters"
    )


class SendSerializer(serializers.Serializer):
    body = serializers.CharField(max_length=4096)
    client_request_key = serializers.UUIDField(help_text="Generated once per send attempt.")


class MarkReadSerializer(serializers.Serializer):
    """The inbound-message generation observed while the staff member opened the thread."""

    unread_revision = serializers.IntegerField(min_value=0)


class AssignmentSerializer(serializers.Serializer):
    """Version observed before claiming or releasing a conversation."""

    assignment_version = serializers.IntegerField(min_value=1)


class IdentitySerializer(serializers.ModelSerializer):
    provider = serializers.CharField(source="channel_account.provider", read_only=True)
    contact_name = serializers.CharField(
        source="contact.display_name", default=None, read_only=True
    )

    class Meta:
        model = ChannelIdentity
        fields = [
            "id",
            "provider",
            "display_handle",
            "link_state",
            "contact",
            "contact_name",
            "linked_at",
            "version",
        ]
        read_only_fields = fields


class LinkSerializer(VersionedSerializer):
    contact = serializers.UUIDField()


class IdentityContactSerializer(VersionedSerializer):
    display_name = serializers.CharField(max_length=200)


class ReplyDeadlineField(serializers.DateTimeField):
    def enforce_timezone(self, value):
        if timezone.is_naive(value):
            raise serializers.ValidationError("Indique a data com fuso horário.")
        return super().enforce_timezone(value)


class ClassifySerializer(serializers.Serializer):
    appointment = serializers.UUIDField()
    reply = serializers.ChoiceField(choices=Message.AppointmentReply.choices)
    follow_up_owner = serializers.UUIDField(required=False)
    follow_up_due_at = ReplyDeadlineField(required=False)

    def validate(self, attrs):
        task_fields = {"follow_up_owner", "follow_up_due_at"}
        provided = task_fields & attrs.keys()
        if attrs["reply"] != Message.AppointmentReply.CONFIRMED and provided != task_fields:
            raise serializers.ValidationError("Indique o responsável e o prazo da tarefa.")
        if attrs["reply"] == Message.AppointmentReply.CONFIRMED and provided:
            raise serializers.ValidationError("Uma confirmação não cria uma tarefa.")
        return attrs
