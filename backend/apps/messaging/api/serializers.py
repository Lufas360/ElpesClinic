from rest_framework import serializers

from apps.core.api.serializers import VersionedSerializer
from apps.messaging.models import ChannelIdentity, Conversation, Message, Provider


class ConversationSerializer(serializers.ModelSerializer):
    provider = serializers.CharField(source="channel_identity.channel_account.provider")
    handle = serializers.CharField(source="channel_identity.display_handle")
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
            "contact",
            "contact_name",
            "link_state",
            "state",
            "waiting_on",
            "unread_count",
            "last_message_at",
            "last_inbound_at",
            "assigned_to",
        ]
        read_only_fields = fields


class MessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Message
        fields = [
            "id",
            "direction",
            "kind",
            "body",
            "template_name",
            "state",
            "sent_at",
            "sent_by",
            "appointment",
            "appointment_reply",
            "error_code",
        ]
        read_only_fields = fields


class InboxQuerySerializer(serializers.Serializer):
    state = serializers.ChoiceField(choices=Conversation.State.choices, default="OPEN")
    provider = serializers.ChoiceField(choices=Provider.choices, required=False)
    unread_only = serializers.BooleanField(default=False)


class SendSerializer(serializers.Serializer):
    body = serializers.CharField(max_length=4096)
    client_request_key = serializers.UUIDField(help_text="Generated once per send attempt.")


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
