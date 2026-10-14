"""Field-level encryption for personal data (RNF-09, rgpd-tecnico.md §1.2, R-ARCH-DATA).

Values are encrypted with AES-256-GCM before they reach Postgres. Each ciphertext is bound to its
column (associated data), so a value copied into another column fails to decrypt. Renaming an
encrypted field or its model therefore needs a data migration that re-encrypts the column. Encrypted
columns can't be filtered; give them a blind index column (`blind_index`) when lookup is needed.
DRF model serializers render them as "[REDACTED]" unless a serializer declares the field, so
showing personal data is always an explicit choice.

Stored format: version byte (0x01) | 12-byte nonce | ciphertext and tag.
"""

import hashlib
import hmac
import json
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings
from django.db import models

VERSION = b"\x01"
NONCE_BYTES = 12
REDACTED = "[REDACTED]"


class DecryptionError(Exception):
    pass


def encrypt(plaintext: str, *, context: str) -> bytes:
    nonce = os.urandom(NONCE_BYTES)
    ciphertext = AESGCM(settings.FIELD_ENCRYPTION_KEY).encrypt(
        nonce, plaintext.encode(), context.encode()
    )
    return VERSION + nonce + ciphertext


def decrypt(blob: bytes, *, context: str) -> str:
    blob = bytes(blob)
    if blob[:1] != VERSION:
        raise DecryptionError("Unknown ciphertext version.")
    nonce, ciphertext = blob[1 : 1 + NONCE_BYTES], blob[1 + NONCE_BYTES :]
    try:
        return (
            AESGCM(settings.FIELD_ENCRYPTION_KEY)
            .decrypt(nonce, ciphertext, context.encode())
            .decode()
        )
    except Exception as error:  # InvalidTag: wrong key, wrong column or tampered data
        raise DecryptionError("Ciphertext could not be decrypted.") from error


def blind_index(value: str, *, purpose: str) -> str:
    """Deterministic HMAC-SHA256 of an already normalized value, for equality lookup only."""
    message = f"{purpose}:{value}".encode()
    return hmac.new(settings.BLIND_INDEX_KEY, message, hashlib.sha256).hexdigest()


class EncryptedTextField(models.BinaryField):
    """A text value stored encrypted. Reads return `str`; only `isnull` lookups are allowed."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("editable", True)
        super().__init__(*args, **kwargs)

    def contribute_to_class(self, cls, name, *args, **kwargs):
        super().contribute_to_class(cls, name, *args, **kwargs)
        self.context = f"{cls._meta.label_lower}.{name}"

    def dump(self, value):
        return value

    def load(self, value):
        return value

    def from_db_value(self, value, expression, connection):
        return None if value is None else self.load(decrypt(value, context=self.context))

    def to_python(self, value):
        return value

    def get_prep_value(self, value):
        if value is None:
            return None
        return encrypt(self.dump(value), context=self.context)

    def get_lookup(self, lookup_name):
        if lookup_name != "isnull":
            return None
        return super().get_lookup(lookup_name)

    def value_to_string(self, obj):
        return REDACTED


class EncryptedJSONField(EncryptedTextField):
    """A JSON value (dict or list) stored encrypted."""

    def dump(self, value):
        return json.dumps(value, separators=(",", ":"), sort_keys=True)

    def load(self, value):
        return json.loads(value)


def is_sensitive(field) -> bool:
    return isinstance(field, EncryptedTextField)


def mask_phone(phone: str | None) -> str:
    """For logs (rgpd-tecnico.md §4.1): +351912345123 → +35****123."""
    if not phone:
        return ""
    return f"{phone[:3]}****{phone[-3:]}" if len(phone) > 6 else "****"


def mask_email(email: str | None) -> str:
    """For logs (rgpd-tecnico.md §4.1): ana@example.pt → a****@example.pt."""
    if not email or "@" not in email:
        return ""
    local, domain = email.split("@", 1)
    return f"{local[:1]}****@{domain}"
