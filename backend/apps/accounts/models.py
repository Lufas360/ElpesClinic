import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone
from django.utils.crypto import salted_hmac

from apps.core.crypto import EncryptedTextField
from apps.core.models import BaseModel


class User(AbstractUser):
    """A staff member. Deactivate instead of deleting (data-model.md, accounts)."""

    class Role(models.TextChoices):
        STAFF = "STAFF", "Equipa"
        ADMIN = "ADMIN", "Administração"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    display_name = models.CharField(max_length=150, blank=True)
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.STAFF)
    session_nonce = models.UUIDField(default=uuid.uuid4)

    @property
    def is_clinic_admin(self) -> bool:
        return self.role == self.Role.ADMIN

    def _get_session_auth_hash(self, secret=None):
        key_salt = "apps.accounts.models.User.get_session_auth_hash"
        return salted_hmac(
            key_salt,
            f"{self.password}:{self.session_nonce}",
            secret=secret,
            algorithm="sha256",
        ).hexdigest()

    def delete(self, *args, **kwargs):
        raise ValueError("Staff accounts are never deleted; deactivate them.")

    def __str__(self) -> str:
        return self.display_name or self.username


class GoogleCalendarConnection(BaseModel):
    """One server-held, encrypted offline grant for each staff member."""

    class State(models.TextChoices):
        CONNECTED = "CONNECTED", "Ligada"
        RECONNECT_REQUIRED = "RECONNECT_REQUIRED", "Voltar a ligar"

    user = models.OneToOneField(User, on_delete=models.PROTECT, related_name="google_connection")
    google_subject = EncryptedTextField()
    account_email = EncryptedTextField()
    refresh_token = EncryptedTextField()
    grant_version = models.UUIDField(default=uuid.uuid4)
    scopes = models.TextField()
    state = models.CharField(max_length=20, choices=State.choices, default=State.CONNECTED)
    connected_at = models.DateTimeField(default=timezone.now)
    last_verified_at = models.DateTimeField(null=True, blank=True)

    def __str__(self) -> str:
        return f"Google Calendar connection {self.id}"


class GoogleCalendarSelection(BaseModel):
    """A calendar explicitly chosen by the connection owner for their private Agenda."""

    connection = models.ForeignKey(
        GoogleCalendarConnection, on_delete=models.PROTECT, related_name="selected_calendars"
    )
    google_calendar_id = models.CharField(max_length=255)
    label = models.CharField(max_length=120)
    time_zone = models.CharField(max_length=64, default="Europe/Lisbon")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["connection", "google_calendar_id"],
                name="google_selection_connection_calendar_unique",
            )
        ]
