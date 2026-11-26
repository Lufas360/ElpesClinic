from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.contacts import selectors, services
from apps.core.api.views import PAGE_PARAMETERS, ListAPIView, paginated
from apps.core.permissions import IsClinicAdmin
from apps.core.request import client_ip

from .serializers import (
    CitizenCardSerializer,
    ConsentSerializer,
    ContactCreateSerializer,
    ContactDetailSerializer,
    ContactExportSerializer,
    ContactSearchSerializer,
    ContactSummarySerializer,
    ContactUpdateSerializer,
    DuplicateResolveSerializer,
    DuplicateSerializer,
)

ADMIN_ONLY_CONTACT_FIELDS = frozenset({"citizen_card", "address"})


class ContactListView(ListAPIView):
    @extend_schema(
        parameters=[ContactSearchSerializer, *PAGE_PARAMETERS],
        responses=paginated(ContactSummarySerializer),
        operation_id="contacts_list",
    )
    def get(self, request):
        query = ContactSearchSerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        contacts = selectors.search_contacts(query=query.validated_data["q"])
        return self.paginate(request, contacts, ContactSummarySerializer)

    @extend_schema(request=ContactCreateSerializer, responses={201: ContactDetailSerializer})
    def post(self, request):
        data = ContactCreateSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        contact = services.create_contact(actor=request.user, **data.validated_data)
        return Response(ContactDetailSerializer(contact).data, status=status.HTTP_201_CREATED)


class ContactDetailView(APIView):
    @extend_schema(responses=ContactDetailSerializer)
    def get(self, request, contact_id):
        return Response(ContactDetailSerializer(selectors.get_contact(contact_id=contact_id)).data)

    @extend_schema(request=ContactUpdateSerializer, responses=ContactDetailSerializer)
    def patch(self, request, contact_id):
        data = ContactUpdateSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        changes = dict(data.validated_data)
        version = changes.pop("version")
        if ADMIN_ONLY_CONTACT_FIELDS.intersection(changes) and not request.user.is_clinic_admin:
            raise PermissionDenied("Só a administração pode alterar dados restritos do contacto.")
        contact = services.update_contact(
            contact=selectors.get_contact(contact_id=contact_id),
            expected_version=version,
            actor=request.user,
            changes=changes,
        )
        return Response(ContactDetailSerializer(contact).data)


class CitizenCardView(APIView):
    """POST, not GET: every reveal is an audited action (RNF-09)."""

    permission_classes = [IsClinicAdmin]

    @extend_schema(request=None, responses=CitizenCardSerializer)
    def post(self, request, contact_id):
        value = services.reveal_citizen_card(
            contact=selectors.get_contact(contact_id=contact_id),
            actor=request.user,
            ip_address=client_ip(request),
        )
        return Response({"citizen_card": value})


class ContactExportView(APIView):
    """ADMIN only, POST not GET: every bulk export writes an EXPORT audit event (RGPD §2, §4.2)."""

    permission_classes = [IsClinicAdmin]

    @extend_schema(request=None, responses=ContactExportSerializer, operation_id="contacts_export")
    def post(self, request):
        rows = services.export_contacts(actor=request.user, ip_address=client_ip(request))
        payload = {"exported_at": timezone.now(), "count": len(rows), "contacts": rows}
        return Response(ContactExportSerializer(payload).data)


class ConsentListView(APIView):
    @extend_schema(responses=ConsentSerializer(many=True))
    def get(self, request, contact_id):
        consents = selectors.contact_consents(
            contact_id=selectors.get_contact(contact_id=contact_id).id
        )
        return Response(ConsentSerializer(consents, many=True).data)

    @extend_schema(request=ConsentSerializer, responses={201: ConsentSerializer})
    def post(self, request, contact_id):
        data = ConsentSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        consent = services.record_consent(
            contact=selectors.get_contact(contact_id=contact_id),
            actor=request.user,
            **data.validated_data,
        )
        return Response(ConsentSerializer(consent).data, status=status.HTTP_201_CREATED)


class DuplicateListView(ListAPIView):
    @extend_schema(
        parameters=PAGE_PARAMETERS,
        responses=paginated(DuplicateSerializer),
        operation_id="duplicates_list",
    )
    def get(self, request):
        return self.paginate(request, selectors.open_duplicates(), DuplicateSerializer)


class DuplicateResolveView(APIView):
    @extend_schema(request=DuplicateResolveSerializer, responses=DuplicateSerializer)
    def post(self, request, duplicate_id):
        data = DuplicateResolveSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        candidate = services.resolve_duplicate(
            candidate=selectors.get_duplicate(duplicate_id=duplicate_id),
            decision=data.validated_data["decision"],
            actor=request.user,
        )
        return Response(DuplicateSerializer(candidate).data)
