import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone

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

    @property
    def is_clinic_admin(self) -> bool:
        return self.role == self.Role.ADMIN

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
    scopes = models.TextField()
    state = models.CharField(max_length=20, choices=State.choices, default=State.CONNECTED)
    connected_at = models.DateTimeField(default=timezone.now)
    last_verified_at = models.DateTimeField(null=True, blank=True)

    def __str__(self) -> str:
        return f"Google Calendar connection {self.id}"
