from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.core.api.serializers import VersionedSerializer
from apps.messaging.models import ChannelIdentity, Conversation, Message, Provider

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


class MessageSerializer(serializers.ModelSerializer):
    body = serializers.SerializerMethodField()
    media_type = serializers.SerializerMethodField()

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
            "error_code",
        ]
        read_only_fields = fields

    def get_body(self, message) -> str:
        return message_text(message.kind, message.body)

    def get_media_type(self, message) -> str | None:
        return (message.media or {}).get("type")


class UnreadSerializer(serializers.Serializer):
    conversations = serializers.IntegerField()


class InboxQuerySerializer(serializers.Serializer):
    state = serializers.ChoiceField(choices=Conversation.State.choices, default="OPEN")
    provider = serializers.ChoiceField(choices=Provider.choices, required=False)
    unread_only = serializers.BooleanField(default=False)


class SendSerializer(serializers.Serializer):
    body = serializers.CharField(max_length=4096)
    client_request_key = serializers.UUIDField(help_text="Generated once per send attempt.")


class MarkReadSerializer(serializers.Serializer):
    """The inbound-message generation observed while the staff member opened the thread."""

    unread_revision = serializers.IntegerField(min_value=0)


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


class ClassifySerializer(serializers.Serializer):
    appointment = serializers.UUIDField()
    reply = serializers.ChoiceField(choices=Message.AppointmentReply.choices)
