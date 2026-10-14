import base64
import uuid

import pytest
from django.core import serializers as django_serializers
from django.db import DatabaseError, connection, models, transaction
from rest_framework import serializers

from apps.core.crypto import (
    REDACTED,
    DecryptionError,
    EncryptedJSONField,
    EncryptedTextField,
    blind_index,
    decrypt,
    encrypt,
    mask_email,
    mask_phone,
)
from apps.core.models import AuditEvent
from apps.core.services import record_audit


class Vault(models.Model):
    """Test-only table, created and dropped around each test that needs it."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    secret = EncryptedTextField(null=True)
    other = EncryptedTextField(null=True)
    payload = EncryptedJSONField(null=True)

    class Meta:
        app_label = "core"


@pytest.fixture
def vault_table(transactional_db):
    with connection.schema_editor() as editor:
        editor.create_model(Vault)
    yield
    with connection.schema_editor() as editor:
        editor.delete_model(Vault)


def raw_column(row_id, column):
    with connection.cursor() as cursor:
        cursor.execute(f"SELECT {column} FROM core_vault WHERE id = %s", [row_id])  # noqa: S608
        return bytes(cursor.fetchone()[0])


def test_round_trip_stores_ciphertext_not_plaintext(vault_table):
    row = Vault.objects.create(secret="12345678 9 ZZ1", payload={"utm": "verao"})

    stored = raw_column(row.id, "secret")
    assert b"12345678" not in stored
    assert Vault.objects.get(id=row.id).secret == "12345678 9 ZZ1"
    assert Vault.objects.get(id=row.id).payload == {"utm": "verao"}


def test_same_value_encrypts_differently_each_time():
    assert encrypt("x", context="c") != encrypt("x", context="c")


def test_ciphertext_moved_to_another_column_fails(vault_table):
    row = Vault.objects.create(secret="valor")
    with connection.cursor() as cursor:
        cursor.execute("UPDATE core_vault SET other = secret WHERE id = %s", [row.id])

    with pytest.raises(DecryptionError):
        Vault.objects.get(id=row.id)


def test_tampered_ciphertext_fails():
    blob = bytearray(encrypt("valor", context="c"))
    blob[-1] ^= 1

    with pytest.raises(DecryptionError):
        decrypt(bytes(blob), context="c")


def test_wrong_key_fails(settings):
    blob = encrypt("valor", context="c")
    settings.FIELD_ENCRYPTION_KEY = base64.b64decode(base64.b64encode(b"k" * 32))

    with pytest.raises(DecryptionError):
        decrypt(blob, context="c")


def test_encrypted_fields_refuse_value_lookups(vault_table):
    with pytest.raises(Exception, match="Unsupported lookup"):
        list(Vault.objects.filter(secret="valor"))
    assert Vault.objects.filter(secret__isnull=True).count() == 0


def test_null_stays_null(vault_table):
    row = Vault.objects.create(secret=None)
    assert Vault.objects.get(id=row.id).secret is None


def test_blind_index_is_deterministic_and_key_and_purpose_bound(settings):
    first = blind_index("+351900000001", purpose="phone")

    assert first == blind_index("+351900000001", purpose="phone")
    assert first != blind_index("+351900000001", purpose="email")
    settings.BLIND_INDEX_KEY = b"k" * 32
    assert first != blind_index("+351900000001", purpose="phone")


def test_log_masks_follow_the_rgpd_format():
    assert mask_phone("+351900000123") == "+35****123"
    assert mask_email("ana@exemplo.pt") == "a****@exemplo.pt"
    assert mask_phone(None) == mask_email("") == ""


def test_audit_redacts_sensitive_fields(vault_table, staff):
    row = Vault.objects.create(secret="novo")

    event = record_audit(
        actor=staff,
        action=AuditEvent.Action.UPDATE,
        entity=row,
        changes={"secret": ["antigo", "novo"], "id": [None, str(row.id)]},
        ip_address="203.0.113.7",
    )

    event.refresh_from_db()
    assert event.changes == {"secret": [REDACTED, REDACTED], "id": [None, str(row.id)]}
    assert event.entity_type == "core.vault"


def test_audit_events_are_append_only(vault_table):
    event = record_audit(actor=None, action=AuditEvent.Action.CREATE, entity=Vault.objects.create())

    with pytest.raises(ValueError):
        event.save()
    with pytest.raises(ValueError):
        event.delete()


@pytest.mark.parametrize("write", ["update", "delete", "bulk_update"])
def test_audit_events_refuse_bulk_writes_in_the_database(vault_table, write):
    event = record_audit(actor=None, action=AuditEvent.Action.CREATE, entity=Vault.objects.create())
    events = AuditEvent.objects.filter(id=event.id)

    with pytest.raises(DatabaseError, match="append-only"), transaction.atomic():
        if write == "update":
            events.update(action="EXPORT")
        elif write == "delete":
            events.delete()
        else:
            event.action = "EXPORT"
            AuditEvent.objects.bulk_update([event], ["action"])

    assert AuditEvent.objects.get(id=event.id).action == "CREATE"


def test_encrypted_values_are_redacted_when_serialized_without_an_explicit_field(vault_table):
    row = Vault.objects.create(secret="12345678", payload={"utm": "verao"})

    class VaultSerializer(serializers.ModelSerializer):
        class Meta:
            model = Vault
            fields = "__all__"

    data = VaultSerializer(row).data
    dumped = django_serializers.serialize("json", [row])

    assert (data["secret"], data["payload"]) == (REDACTED, REDACTED)
    assert "12345678" not in dumped and "verao" not in dumped
