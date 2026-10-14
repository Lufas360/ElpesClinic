"""Background jobs (django-tasks). Tasks only call services (R-ARCH-LAYERS)."""

from django.utils import timezone
from django_tasks import task

from . import services


@task()
def dispatch_due_notifications() -> int:
    return services.dispatch_due_notifications(now=timezone.now())


@task()
def expire_past_appointments() -> int:
    return services.expire_past_appointments(now=timezone.now())


@task()
def sync_calendars() -> int:
    return services.sync_active_calendars()
