from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.contacts import selectors as contacts
from apps.core.api.serializers import VersionedSerializer
from apps.core.api.views import PAGE_PARAMETERS, ListAPIView, paginated
from apps.journey import selectors, services

from .serializers import (
    BoardQuerySerializer,
    CardSerializer,
    CardUpdateSerializer,
    ClinicServiceSerializer,
    FollowUpSerializer,
    MoveCardSerializer,
    NoteSerializer,
    OwnerQuerySerializer,
    StageHistorySerializer,
)


class ServiceListView(APIView):
    @extend_schema(responses=ClinicServiceSerializer(many=True))
    def get(self, request):
        return Response(ClinicServiceSerializer(selectors.active_services(), many=True).data)


class BoardView(APIView):
    """The whole board in one call; the clinic has hundreds of cards, not millions."""

    @extend_schema(parameters=[BoardQuerySerializer], responses=CardSerializer(many=True))
    def get(self, request):
        query = BoardQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        cards = selectors.board(
            owner_id=query.validated_data.get("owner"),
            service_id=query.validated_data.get("service"),
        )
        return Response(CardSerializer(cards, many=True).data)


class CardView(APIView):
    @extend_schema(request=CardUpdateSerializer, responses=CardSerializer)
    def patch(self, request, card_id):
        data = CardUpdateSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        values = data.validated_data
        card, version = selectors.get_card(card_id=card_id), values["version"]
        if "service_of_interest" in values:
            card = services.set_service_of_interest(
                card=card,
                service=values["service_of_interest"],
                expected_version=version,
                actor=request.user,
            )
        else:
            card = services.assign_owner(
                card=card, owner=values["owner"], expected_version=version, actor=request.user
            )
        return Response(CardSerializer(card).data)


class MoveCardView(APIView):
    @extend_schema(request=MoveCardSerializer, responses=CardSerializer)
    def post(self, request, card_id):
        data = MoveCardSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        card = services.move_card(
            card=selectors.get_card(card_id=card_id),
            to_stage=data.validated_data["to_stage"],
            expected_version=data.validated_data["version"],
            reason=data.validated_data["reason"],
            actor=request.user,
        )
        return Response(CardSerializer(card).data)


class CardHistoryView(APIView):
    @extend_schema(responses=StageHistorySerializer(many=True))
    def get(self, request, card_id):
        history = selectors.card_history(card_id=selectors.get_card(card_id=card_id).id)
        return Response(StageHistorySerializer(history, many=True).data)


class NoteListView(ListAPIView):
    @extend_schema(
        parameters=PAGE_PARAMETERS,
        responses=paginated(NoteSerializer),
        operation_id="contact_notes_list",
    )
    def get(self, request, contact_id):
        contact = contacts.get_contact(contact_id=contact_id)  # 404 for unknown contacts
        return self.paginate(
            request, selectors.contact_notes(contact_id=contact.id), NoteSerializer
        )

    @extend_schema(request=NoteSerializer, responses={201: NoteSerializer})
    def post(self, request, contact_id):
        data = NoteSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        contact = contacts.get_contact(contact_id=contact_id)
        note = services.add_note(
            contact_id=contact.id, body=data.validated_data["body"], author=request.user
        )
        return Response(NoteSerializer(note).data, status=status.HTTP_201_CREATED)


class FollowUpListView(ListAPIView):
    @extend_schema(
        parameters=[OwnerQuerySerializer, *PAGE_PARAMETERS],
        responses=paginated(FollowUpSerializer),
        operation_id="follow_ups_list",
    )
    def get(self, request):
        query = OwnerQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        follow_ups = selectors.due_follow_ups(owner_id=query.validated_data.get("owner"))
        return self.paginate(request, follow_ups, FollowUpSerializer)

    @extend_schema(request=FollowUpSerializer, responses={201: FollowUpSerializer})
    def post(self, request):
        data = FollowUpSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        values = data.validated_data
        follow_up = services.create_follow_up(
            contact_id=values["contact"].id,
            title=values["title"],
            due_at=values["due_at"],
            owner=values["owner"],
            waiting_on=values["waiting_on"],
            actor=request.user,
        )
        return Response(FollowUpSerializer(follow_up).data, status=status.HTTP_201_CREATED)


class CompleteFollowUpView(APIView):
    @extend_schema(request=VersionedSerializer, responses=FollowUpSerializer)
    def post(self, request, follow_up_id):
        data = VersionedSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        follow_up = services.complete_follow_up(
            follow_up=selectors.get_follow_up(follow_up_id=follow_up_id),
            expected_version=data.validated_data["version"],
            actor=request.user,
        )
        return Response(FollowUpSerializer(follow_up).data)
