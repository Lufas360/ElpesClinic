"""Canonical forms for lookup and duplicate detection (RF-04). Portugal is the default region."""

import phonenumbers

DEFAULT_REGION = "PT"


def normalize_phone(raw: str | None) -> str | None:
    """E.164 (+351912345678) or None when the input isn't a valid number."""
    if not raw or not raw.strip():
        return None
    try:
        number = phonenumbers.parse(raw, DEFAULT_REGION)
    except phonenumbers.NumberParseException:
        return None
    if not phonenumbers.is_valid_number(number):
        return None
    return phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164)


def normalize_email(raw: str | None) -> str | None:
    if not raw or "@" not in raw:
        return None
    return raw.strip().lower()
