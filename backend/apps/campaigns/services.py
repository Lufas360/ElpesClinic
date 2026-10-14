"""Lead intake (RF-01, RF-18, RF-19, RF-25, RF-26, RNF-03)."""

from .models import LeadSubmission


def process_meta_lead(*, leadgen_id: str) -> LeadSubmission:
    """Fetch a Meta lead form submission and run it through intake once (RF-25)."""
    raise NotImplementedError("TEE-29")
