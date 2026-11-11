from rest_framework import serializers

from apps.core.api.serializers import VersionedSerializer
from apps.scheduling.models import Appointment, Calendar


class CalendarSerializer(serializers.ModelSerializer):
    class Meta:
        model = Calendar
        fields = ["id", "label", "time_zone", "last_synced_at"]


class SyncResultSerializer(serializers.Serializer):
    synced = serializers.IntegerField()


class AppointmentSerializer(serializers.ModelSerializer):
    version = serializers.IntegerField(read_only=True)
    has_pending_change = serializers.SerializerMethodField()

    def get_has_pending_change(self, obj) -> bool:
        return bool(obj.pending_change)

    contact_name = serializers.CharField(source="contact.display_name", read_only=True)
    contact_source = serializers.CharField(source="contact.source", read_only=True)
    contact_stage = serializers.CharField(
        source="contact.journey_card.stage", default=None, read_only=True
    )
    service_name = serializers.CharField(source="service.label", default="Consulta", read_only=True)
    calendar_name = serializers.SerializerMethodField()

    def get_calendar_name(self, obj) -> str:
        return obj.calendar.label if obj.calendar_id else "Google pessoal"

    owner_name = serializers.CharField(source="created_by.display_name", read_only=True)

    class Meta:
        model = Appointment
        fields = [
            "id",
            "calendar",
            "contact",
            "contact_name",
            "contact_source",
            "contact_stage",
            "service_name",
            "calendar_name",
            "owner_name",
            "client_request_key",
            "has_pending_change",
            "service",
            "state",
            "is_first_consultation",
            "starts_at",
            "ends_at",
            "time_zone",
            "sync_state",
            "version",
        ]


class AgendaQuerySerializer(serializers.Serializer):
    start = serializers.DateTimeField()
    end = serializers.DateTimeField()

    def validate(self, attrs):
        if attrs["end"] <= attrs["start"]:
            raise serializers.ValidationError({"end": "O fim tem de ser depois do início."})
        return attrs


class TimeRangeSerializer(serializers.Serializer):
    starts_at = serializers.DateTimeField()
    ends_at = serializers.DateTimeField()

    def validate(self, attrs):
        if attrs["ends_at"] <= attrs["starts_at"]:
            raise serializers.ValidationError({"ends_at": "O fim tem de ser depois do início."})
        return attrs


class BookSerializer(TimeRangeSerializer):
    contact = serializers.UUIDField(required=False)
    contact_name = serializers.CharField(required=False, max_length=80, trim_whitespace=True)
    calendar = serializers.UUIDField(required=False)
    service = serializers.UUIDField(required=False, allow_null=True)
    client_request_key = serializers.UUIDField(help_text="Generated once per booking attempt.")

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if bool(attrs.get("contact")) == bool(attrs.get("contact_name")):
            raise serializers.ValidationError("Escolha um contacto ou indique um novo nome.")
        return attrs


class RescheduleSerializer(TimeRangeSerializer, VersionedSerializer):
    pass


class CancelSerializer(VersionedSerializer):
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class AttendanceSerializer(VersionedSerializer):
    attended = serializers.BooleanField()


class BookingContactSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    display_name = serializers.CharField()


class BookingServiceSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    label = serializers.CharField()


class PersonalCalendarSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    label = serializers.CharField()


class AgendaOptionsSerializer(serializers.Serializer):
    calendars = CalendarSerializer(many=True)
    personal_calendars = PersonalCalendarSerializer(many=True)
    contacts = BookingContactSerializer(many=True)
    services = BookingServiceSerializer(many=True)
    integrations = serializers.ChoiceField(choices=["fake", "live"])
    connection_state = serializers.ChoiceField(choices=["DEMO", "CONFIGURED", "DISCONNECTED"])


class ExternalEventSerializer(serializers.Serializer):
    id = serializers.CharField()
    calendar = serializers.UUIDField()
    title = serializers.CharField()
    starts_at = serializers.DateTimeField()
    ends_at = serializers.DateTimeField()


class ReconciliationItemSerializer(serializers.Serializer):
    appointment_id = serializers.UUIDField(allow_null=True)
    appointment_version = serializers.IntegerField(allow_null=True)
    calendar = serializers.UUIDField()
    calendar_name = serializers.CharField()
    calendar_active = serializers.BooleanField()
    google_event_id = serializers.CharField(allow_null=True)
    google_etag = serializers.CharField(allow_null=True)
    pending_export_target = serializers.UUIDField(allow_null=True)
    appointment_state = serializers.CharField(allow_null=True)
    sync_state = serializers.CharField(allow_null=True)
    contact_name = serializers.CharField(allow_null=True)
    title = serializers.CharField()
    starts_at = serializers.DateTimeField()
    ends_at = serializers.DateTimeField()
    status = serializers.ChoiceField(
        choices=[
            "MATCHED",
            "BACKEND_ONLY",
            "GOOGLE_ONLY",
            "UNVERIFIED",
            "MOVED_IN_GOOGLE",
            "CANCELLED_IN_GOOGLE",
            "CANCELLED_IN_BACKEND",
            "CANCELLED",
        ]
    )


class ReconciliationInventorySerializer(serializers.Serializer):
    items = ReconciliationItemSerializer(many=True)
    unavailable_calendars = serializers.ListField(child=serializers.UUIDField())


class PersonalReconciliationItemSerializer(serializers.Serializer):
    calendar = serializers.UUIDField()
    calendar_name = serializers.CharField()
    google_event_id = serializers.CharField()
    google_etag = serializers.CharField()
    title = serializers.CharField()
    starts_at = serializers.DateTimeField()
    ends_at = serializers.DateTimeField()
    status = serializers.ChoiceField(choices=["GOOGLE_ONLY"])


class PersonalReconciliationInventorySerializer(serializers.Serializer):
    items = PersonalReconciliationItemSerializer(many=True)
    unavailable_calendars = serializers.ListField(child=serializers.UUIDField())
    reconnect_required = serializers.BooleanField()


class ReconciliationExportSerializer(VersionedSerializer):
    target_calendar = serializers.UUIDField()


class ReconciliationImportSerializer(serializers.Serializer):
    calendar = serializers.UUIDField()
    google_event_id = serializers.CharField(max_length=255)
    reviewed_etag = serializers.CharField(max_length=100)
    contact = serializers.UUIDField()


class PersonalReconciliationImportSerializer(ReconciliationImportSerializer):
    pass
