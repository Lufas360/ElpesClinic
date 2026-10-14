"""Background jobs (django-tasks). Tasks only call services (R-ARCH-LAYERS)."""

from django.utils import timezone
from django_tasks import task

from . import services


@task()
def anonymize_withdrawn_contacts() -> int:
    return services.anonymize_withdrawn_contacts(now=timezone.now())
