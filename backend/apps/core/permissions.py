from rest_framework.permissions import BasePermission


class IsStaff(BasePermission):
    """The default for every endpoint: a signed-in, active staff account (RF-21)."""

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_active)


class IsClinicAdmin(IsStaff):
    """ADMIN role only, e.g. the Cartão de Cidadão and exports (rgpd-tecnico.md §2)."""

    def has_permission(self, request, view):
        return super().has_permission(request, view) and request.user.is_clinic_admin
