class ProviderError(Exception):
    """A provider call failed. `code` is safe to store and show; never put personal data in it."""

    code = "provider_error"


class ProviderUnavailable(ProviderError):
    """Timeout or 5xx: the write may or may not have happened. Reconcile before retrying."""

    code = "provider_unavailable"

    def __init__(self, *args, dispatched: bool = True):
        super().__init__(*args)
        self.dispatched = dispatched


class ProviderConflict(ProviderError):
    """The remote object changed since we read it (etag mismatch)."""

    code = "provider_conflict"


class ProviderNotFound(ProviderError):
    code = "provider_not_found"


class ProviderRejected(ProviderError):
    """The provider refused the request, e.g. outside the WhatsApp 24-hour window."""

    code = "provider_rejected"
