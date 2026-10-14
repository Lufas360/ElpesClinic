import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models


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
