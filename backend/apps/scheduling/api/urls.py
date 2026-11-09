from django.urls import path

from . import views

urlpatterns = [
    path("agenda/options", views.AgendaOptionsView.as_view()),
    path("calendar-events", views.ExternalEventListView.as_view()),
    path("calendars", views.CalendarListView.as_view()),
    path("calendars/sync", views.CalendarSyncView.as_view()),
    path("calendars/personal/sync", views.PersonalCalendarSyncView.as_view()),
    path("appointments", views.AppointmentListView.as_view()),
    path("appointments/reconciliation", views.ReconciliationInventoryView.as_view()),
    path(
        "appointments/reconciliation/personal", views.PersonalReconciliationInventoryView.as_view()
    ),
    path("appointments/reconciliation/import", views.ReconciliationImportView.as_view()),
    path(
        "appointments/reconciliation/personal/import",
        views.PersonalReconciliationImportView.as_view(),
    ),
    path(
        "appointments/<uuid:appointment_id>/reconciliation/export",
        views.ReconciliationExportView.as_view(),
    ),
    path("appointments/<uuid:appointment_id>/reschedule", views.RescheduleView.as_view()),
    path("appointments/<uuid:appointment_id>/cancel", views.CancelView.as_view()),
    path("appointments/<uuid:appointment_id>/retry", views.RetryView.as_view()),
    path("appointments/<uuid:appointment_id>/attendance", views.AttendanceView.as_view()),
]
