from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.services import mark_google_reconnect_required
from apps.core.api.serializers import VersionedSerializer
from apps.scheduling import selectors, services

from .serializers import (
    AgendaOptionsSerializer,
    AgendaQuerySerializer,
    AppointmentSerializer,
    AttendanceSerializer,
    BookSerializer,
    CalendarSerializer,
    CancelSerializer,
    ExternalEventSerializer,
    PersonalReconciliationImportSerializer,
    PersonalReconciliationInventorySerializer,
    ReconciliationExportSerializer,
    ReconciliationImportSerializer,
    ReconciliationInventorySerializer,
    RescheduleSerializer,
    SyncResultSerializer,
)


class CalendarListView(APIView):
    @extend_schema(responses=CalendarSerializer(many=True))
    def get(self, request):
        return Response(CalendarSerializer(selectors.active_calendars(), many=True).data)


class CalendarSyncView(APIView):
    @extend_schema(request=None, responses=SyncResultSerializer)
    def post(self, request):
        return Response({"synced": services.sync_active_calendars()})


class PersonalCalendarSyncView(APIView):
    @extend_schema(request=None, responses=SyncResultSerializer)
    def post(self, request):
        return Response({"synced": services.sync_personal_appointments(user=request.user)})


class AgendaOptionsView(APIView):
    @extend_schema(responses=AgendaOptionsSerializer)
    def get(self, request):
        return Response(AgendaOptionsSerializer(selectors.agenda_options(user=request.user)).data)


class ExternalEventListView(APIView):
    @extend_schema(parameters=[AgendaQuerySerializer], responses=ExternalEventSerializer(many=True))
    def get(self, request):
        query = AgendaQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        events, clinic_status, personal_status, personal_reconnect = selectors.external_events(
            **query.validated_data, user=request.user
        )
        if personal_reconnect:
            mark_google_reconnect_required(user=request.user, grant_version=personal_reconnect)
        response = Response(ExternalEventSerializer(events, many=True).data)
        if clinic_status:
            response["X-Clinic-Calendar-Status"] = clinic_status
        if personal_status:
            response["X-Personal-Calendar-Status"] = personal_status
        if personal_reconnect:
            response["X-Personal-Calendar-Status"] = "reconnect_required"
        return response


class AppointmentListView(APIView):
    @extend_schema(
        parameters=[
            OpenApiParameter("start", str, required=True, description="ISO 8601 instant"),
            OpenApiParameter("end", str, required=True, description="ISO 8601 instant"),
        ],
        responses=AppointmentSerializer(many=True),
    )
    def get(self, request):
        query = AgendaQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        appointments = selectors.agenda(**query.validated_data, user=request.user)
        return Response(AppointmentSerializer(appointments, many=True).data)

    @extend_schema(request=BookSerializer, responses={201: AppointmentSerializer})
    def post(self, request):
        data = BookSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        values = data.validated_data
        appointment = services.book_appointment(
            contact_id=values.get("contact"),
            contact_name=values.get("contact_name"),
            calendar_id=values.get("calendar"),
            starts_at=values["starts_at"],
            ends_at=values["ends_at"],
            service_id=values.get("service"),
            client_request_key=values["client_request_key"],
            actor=request.user,
        )
        return Response(AppointmentSerializer(appointment).data, status=status.HTTP_201_CREATED)


class ReconciliationInventoryView(APIView):
    @extend_schema(parameters=[AgendaQuerySerializer], responses=ReconciliationInventorySerializer)
    def get(self, request):
        query = AgendaQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        inventory = selectors.reconciliation_inventory(**query.validated_data)
        return Response(ReconciliationInventorySerializer(inventory).data)


class PersonalReconciliationInventoryView(APIView):
    @extend_schema(
        parameters=[AgendaQuerySerializer], responses=PersonalReconciliationInventorySerializer
    )
    def get(self, request):
        query = AgendaQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        inventory = selectors.personal_reconciliation_inventory(
            **query.validated_data, user=request.user
        )
        if inventory["_reconnect_version"]:
            mark_google_reconnect_required(
                user=request.user, grant_version=inventory["_reconnect_version"]
            )
        return Response(PersonalReconciliationInventorySerializer(inventory).data)


class ReconciliationExportView(APIView):
    @extend_schema(request=ReconciliationExportSerializer, responses=AppointmentSerializer)
    def post(self, request, appointment_id):
        data = ReconciliationExportSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        appointment = services.export_backend_appointment(
            appointment_id=appointment_id,
            expected_version=data.validated_data["version"],
            target_calendar_id=data.validated_data["target_calendar"],
            actor=request.user,
        )
        return Response(AppointmentSerializer(appointment).data)


class ReconciliationImportView(APIView):
    @extend_schema(request=ReconciliationImportSerializer, responses=AppointmentSerializer)
    def post(self, request):
        data = ReconciliationImportSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        values = data.validated_data
        appointment = services.import_google_event(
            calendar_id=values["calendar"],
            google_event_id=values["google_event_id"],
            reviewed_etag=values["reviewed_etag"],
            contact_id=values["contact"],
            actor=request.user,
        )
        return Response(AppointmentSerializer(appointment).data)


class PersonalReconciliationImportView(APIView):
    @extend_schema(request=PersonalReconciliationImportSerializer, responses=AppointmentSerializer)
    def post(self, request):
        data = PersonalReconciliationImportSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        values = data.validated_data
        appointment = services.import_personal_google_event(
            calendar_id=values["calendar"],
            google_event_id=values["google_event_id"],
            reviewed_etag=values["reviewed_etag"],
            contact_id=values["contact"],
            actor=request.user,
        )
        return Response(AppointmentSerializer(appointment).data)


class RescheduleView(APIView):
    @extend_schema(request=RescheduleSerializer, responses=AppointmentSerializer)
    def post(self, request, appointment_id):
        data = RescheduleSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        appointment = services.reschedule_appointment(
            appointment=selectors.get_appointment(appointment_id=appointment_id, user=request.user),
            starts_at=data.validated_data["starts_at"],
            ends_at=data.validated_data["ends_at"],
            expected_version=data.validated_data["version"],
            actor=request.user,
        )
        return Response(AppointmentSerializer(appointment).data)


class CancelView(APIView):
    @extend_schema(request=CancelSerializer, responses=AppointmentSerializer)
    def post(self, request, appointment_id):
        data = CancelSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        appointment = services.cancel_appointment(
            appointment=selectors.get_appointment(appointment_id=appointment_id, user=request.user),
            expected_version=data.validated_data["version"],
            reason=data.validated_data["reason"],
            actor=request.user,
        )
        return Response(AppointmentSerializer(appointment).data)


class AttendanceView(APIView):
    @extend_schema(request=AttendanceSerializer, responses=AppointmentSerializer)
    def post(self, request, appointment_id):
        data = AttendanceSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        appointment = services.record_attendance(
            appointment=selectors.get_appointment(appointment_id=appointment_id, user=request.user),
            attended=data.validated_data["attended"],
            expected_version=data.validated_data["version"],
            actor=request.user,
        )
        return Response(AppointmentSerializer(appointment).data)


class RetryView(APIView):
    @extend_schema(request=VersionedSerializer, responses=AppointmentSerializer)
    def post(self, request, appointment_id):
        data = VersionedSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        appointment = services.retry_appointment(
            appointment=selectors.get_appointment(appointment_id=appointment_id, user=request.user),
            expected_version=data.validated_data["version"],
            actor=request.user,
        )
        return Response(AppointmentSerializer(appointment).data)
