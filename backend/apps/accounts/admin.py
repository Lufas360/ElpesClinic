from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class StaffUserAdmin(UserAdmin):
    fieldsets = (*UserAdmin.fieldsets, ("Elpes", {"fields": ("display_name", "role")}))
    list_display = ("username", "display_name", "role", "is_active")
    list_filter = ("role", "is_active")

    def has_delete_permission(self, request, obj=None):
        return False  # deactivate instead (data-model.md, accounts)
