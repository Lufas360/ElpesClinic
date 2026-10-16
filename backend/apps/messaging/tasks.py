"""Background jobs (django-tasks). Tasks only call services (R-ARCH-LAYERS)."""

from uuid import UUID

from django.utils import timezone
from django_tasks import task

from . import services


@task()
def process_webhook(delivery_id: str) -> None:
    services.process_stored_webhook(delivery_id=UUID(delivery_id))


@task()
def purge_webhook_payloads() -> int:
    return services.purge_webhook_payloads(now=timezone.now())


@task()
def reconcile_interrupted_dispatches() -> int:
    """Expose safe interrupted-send reconciliation to the existing task runner."""
    return services.reconcile_interrupted_dispatches(now=timezone.now())
