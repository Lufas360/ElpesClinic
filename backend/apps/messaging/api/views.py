import hmac

from django.conf import settings
from django.http import HttpResponse
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.api.serializers import VersionedSerializer
from apps.core.api.views import PAGE_PARAMETERS, ListAPIView, paginated
from apps.core.request import client_ip
from apps.messaging import selectors, services
from apps.messaging.models import WebhookDelivery

from .serializers import (
    AssignmentSerializer,
    ClassifySerializer,
    ConversationSerializer,
    IdentityContactSerializer,
    IdentitySerializer,
    InboxQuerySerializer,
    LinkSerializer,
    MarkReadSerializer,
    MessageSerializer,
    NotificationAttentionPageSerializer,
    NotificationAttentionQuerySerializer,
    NotificationAttentionSerializer,
    NotificationRecheckSerializer,
    SendSerializer,
    UnreadSerializer,
)


class InboxView(ListAPIView):
    @extend_schema(
        parameters=[InboxQuerySerializer, *PAGE_PARAMETERS],
        responses=paginated(ConversationSerializer),
        operation_id="conversations_list",
    )
    def get(self, request):
        query = InboxQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        return self.paginate(
            request, selectors.inbox(**query.validated_data), ConversationSerializer
        )


class UnreadView(APIView):
    @extend_schema(responses=UnreadSerializer)
    def get(self, request):
        return Response({"conversations": selectors.unread_count()})


class NotificationAttentionView(ListAPIView):
    @extend_schema(
        parameters=[NotificationAttentionQuerySerializer, *PAGE_PARAMETERS],
        responses=NotificationAttentionPageSerializer,
        operation_id="notification_attention_list",
    )
    def get(self, request):
        query = NotificationAttentionQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        rows = selectors.notification_attention(user=request.user, **query.validated_data)
        response = self.paginate(request, rows, NotificationAttentionSerializer)
        response.data.update(selectors.notification_attention_counts(user=request.user))
        return response


class NotificationFollowUpView(APIView):
    @extend_schema(
        request={
            "application/json": {"type": "object", "properties": {}, "additionalProperties": False}
        },
        responses=NotificationAttentionSerializer,
    )
    def post(self, request, job_id):
        data = NotificationRecheckSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        services.recheck_notification_follow_up(job_id=job_id, actor=request.user)
        row = selectors.get_notification_for_recheck(job_id=job_id, user=request.user)
        return Response(NotificationAttentionSerializer(row, context={"request": request}).data)


class ConversationMessagesView(ListAPIView):
    @extend_schema(
        parameters=PAGE_PARAMETERS,
        responses=paginated(MessageSerializer),
        operation_id="conversation_messages_list",
    )
    def get(self, request, conversation_id):
        messages = selectors.conversation_messages(conversation_id=conversation_id)
        return self.paginate(request, messages, MessageSerializer)

    @extend_schema(request=SendSerializer, responses={201: MessageSerializer})
    def post(self, request, conversation_id):
        data = SendSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        message = services.send_message(
            conversation=selectors.get_conversation(conversation_id=conversation_id),
            body=data.validated_data["body"],
            client_request_key=data.validated_data["client_request_key"],
            actor=request.user,
        )
        return Response(MessageSerializer(message).data, status=status.HTTP_201_CREATED)


class MarkReadView(APIView):
    @extend_schema(request=MarkReadSerializer, responses=ConversationSerializer)
    def post(self, request, conversation_id):
        data = MarkReadSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        services.mark_read(
            conversation=selectors.get_conversation(conversation_id=conversation_id),
            observed_unread_revision=data.validated_data["unread_revision"],
            actor=request.user,
        )
        conversation = selectors.get_inbox_conversation(conversation_id=conversation_id)
        return Response(ConversationSerializer(conversation).data)


class ClaimConversationView(APIView):
    @extend_schema(request=AssignmentSerializer, responses=ConversationSerializer)
    def post(self, request, conversation_id):
        data = AssignmentSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        conversation = services.claim_conversation(
            conversation=selectors.get_conversation(conversation_id=conversation_id),
            expected_assignment_version=data.validated_data["assignment_version"],
            actor=request.user,
            ip_address=client_ip(request),
        )
        return Response(
            ConversationSerializer(
                selectors.get_inbox_conversation(conversation_id=conversation.id)
            ).data
        )


class ReleaseConversationView(APIView):
    @extend_schema(request=AssignmentSerializer, responses=ConversationSerializer)
    def post(self, request, conversation_id):
        data = AssignmentSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        conversation = services.release_conversation(
            conversation=selectors.get_conversation(conversation_id=conversation_id),
            expected_assignment_version=data.validated_data["assignment_version"],
            actor=request.user,
            ip_address=client_ip(request),
        )
        return Response(
            ConversationSerializer(
                selectors.get_inbox_conversation(conversation_id=conversation.id)
            ).data
        )


class IdentityReviewView(ListAPIView):
    """Identities whose number matches existing contacts, waiting for a staff decision."""

    @extend_schema(
        parameters=PAGE_PARAMETERS,
        responses=paginated(IdentitySerializer),
        operation_id="channel_identities_review_list",
    )
    def get(self, request):
        return self.paginate(request, selectors.identities_to_review(), IdentitySerializer)


class LinkIdentityView(APIView):
    @extend_schema(request=LinkSerializer, responses=IdentitySerializer)
    def post(self, request, identity_id):
        data = LinkSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        identity = services.link_identity(
            identity=selectors.get_identity(identity_id=identity_id),
            contact_id=data.validated_data["contact"],
            expected_version=data.validated_data["version"],
            actor=request.user,
            ip_address=client_ip(request),
        )
        return Response(IdentitySerializer(identity).data)


class IdentityContactView(APIView):
    @extend_schema(request=IdentityContactSerializer, responses={201: IdentitySerializer})
    def post(self, request, identity_id):
        data = IdentityContactSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        identity = services.create_contact_for_identity(
            identity=selectors.get_identity(identity_id=identity_id),
            display_name=data.validated_data["display_name"],
            expected_version=data.validated_data["version"],
            actor=request.user,
            ip_address=client_ip(request),
        )
        return Response(IdentitySerializer(identity).data, status=status.HTTP_201_CREATED)


class UnlinkIdentityView(APIView):
    @extend_schema(request=VersionedSerializer, responses=IdentitySerializer)
    def post(self, request, identity_id):
        data = VersionedSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        identity = services.unlink_identity(
            identity=selectors.get_identity(identity_id=identity_id),
            expected_version=data.validated_data["version"],
            actor=request.user,
            ip_address=client_ip(request),
        )
        return Response(IdentitySerializer(identity).data)


class ClassifyReplyView(APIView):
    @extend_schema(request=ClassifySerializer, responses=MessageSerializer)
    def post(self, request, message_id):
        data = ClassifySerializer(data=request.data)
        data.is_valid(raise_exception=True)
        message = services.handle_appointment_reply(
            message=selectors.get_message(message_id=message_id),
            appointment_id=data.validated_data["appointment"],
            reply=data.validated_data["reply"],
            follow_up_owner=data.validated_data.get("follow_up_owner"),
            follow_up_due_at=data.validated_data.get("follow_up_due_at"),
            actor=request.user,
        )
        return Response(MessageSerializer(message).data)


META_SOURCES = {
    "whatsapp": WebhookDelivery.Source.META_WHATSAPP,
    "instagram": WebhookDelivery.Source.META_INSTAGRAM,
    "messenger": WebhookDelivery.Source.META_MESSENGER,
    "leadgen": WebhookDelivery.Source.META_LEADGEN,
}


class MetaWebhookView(APIView):
    """Public: Meta calls it. GET answers the subscription handshake; POST must be signed."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(
        parameters=[
            OpenApiParameter("hub.mode", str),
            OpenApiParameter("hub.verify_token", str),
            OpenApiParameter("hub.challenge", str),
        ],
        responses={200: str},
    )
    def get(self, request, source):
        params = request.query_params
        token = settings.META_VERIFY_TOKEN
        if source not in META_SOURCES:
            raise NotFound()
        if (
            not token
            or params.get("hub.mode") != "subscribe"
            # Constant-time comparison: the token is a shared secret.
            or not hmac.compare_digest(params.get("hub.verify_token", "").encode(), token.encode())
        ):
            raise PermissionDenied("Webhook verification failed.")
        return HttpResponse(params.get("hub.challenge", ""), content_type="text/plain")

    @extend_schema(request=None, responses={200: None})
    def post(self, request, source):
        if source not in META_SOURCES:
            raise NotFound()
        delivery = services.store_webhook(
            provider=META_SOURCES[source],
            body=request.body,
            signature=request.headers.get("X-Hub-Signature-256"),
        )
        if delivery is None:
            raise PermissionDenied("Invalid webhook signature.")
        return HttpResponse(status=200)
