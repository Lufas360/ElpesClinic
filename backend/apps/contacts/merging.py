"""What services do when the contact they are waiting for is merged into another."""

from collections.abc import Callable
from functools import wraps

from apps.core.errors import ConflictError


class ContactMerged(ConflictError):
    """The contact a service was waiting for is now merged into another."""


def follow_merge(service: Callable) -> Callable:
    """Staff can merge a contact while `service` waits for it, and then the one that stayed
    (RF-04). Each time the service raises ContactMerged and runs again, to find everything with
    whoever stayed."""

    @wraps(service)
    def run(**kwargs):
        while True:
            try:
                return service(**kwargs)
            except ContactMerged:
                continue

    return run
