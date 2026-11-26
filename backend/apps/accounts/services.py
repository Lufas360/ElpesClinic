"""Writes for staff authentication, accounts, and external connections."""

import secrets
import uuid

from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.db import IntegrityError, connection, transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from apps.core.errors import ConflictError, DomainError, InvalidCredentialsError
from apps.core.models import AuditEvent
from apps.core.services import record_audit
from apps.integrations import google_oauth, providers
from apps.integrations.errors import ProviderError, ProviderUnavailable
from apps.integrations.google_calendar import CalendarAuthorizationRequired

from .models import GoogleCalendarConnection, GoogleCalendarSelection, User

ALLOWED_ROLES = frozenset({User.Role.STAFF, User.Role.ADMIN})
STAFF_UPDATE_FIELDS = frozenset({"display_name", "role", "is_active"})


def _require_admin(actor: User) -> None:
    if not actor or not actor.is_active or not actor.is_clinic_admin:
        raise PermissionDenied("Só a administração pode gerir contas de equipa.")


def sign_in_staff(*, request, username: str, password: str) -> User:
    """Authenticate an active staff member into a fresh Django session (RF-21, R-SECURITY)."""
    user = authenticate(request=request, username=username, password=password)
    if user is None or not user.is_active or user.role not in ALLOWED_ROLES:
        raise InvalidCredentialsError()
    # Always flush before login so pre-login anonymous data is wiped and same-user re-login
    # rotates and deletes the previous session key (session fixation protection).
    request.session.flush()
    login(request, user)
    return user


def sign_out_staff(*, request) -> None:
    """Flush the current staff session so its cookie can never be replayed."""
    logout(request)


@transaction.atomic
def revoke_own_sessions(*, request, actor: User, ip_address: str | None = None) -> User:
    """Rotate the caller's session nonce and flush the current session (invalidates all devices)."""
    user = User.objects.select_for_update().get(id=actor.id)
    user.session_nonce = uuid.uuid4()
    user.save(update_fields=["session_nonce"])
    record_audit(
        actor=user,
        action=AuditEvent.Action.UPDATE,
        entity=user,
        changes={"sessions_revoked": [False, True]},
        ip_address=ip_address,
    )
    logout(request)
    return user


@transaction.atomic
def create_staff_user(
    *,
    actor: User,
    username: str,
    password: str,
    display_name: str = "",
    role: str = User.Role.STAFF,
    ip_address: str | None = None,
) -> User:
    """ADMIN creates an individual active staff account; password is never audited (RF-21)."""
    _require_admin(actor)
    username = User.normalize_username(username)
    if role not in ALLOWED_ROLES:
        raise DomainError({"code": "invalid_role", "message": "Perfil inválido."})
    if not password:
        raise DomainError({"code": "invalid_password", "message": "A palavra-passe é obrigatória."})
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT pg_advisory_xact_lock(hashtext(%s))", [f"accounts.username:{username.lower()}"]
        )
    if User.objects.filter(username__iexact=username).exists():
        raise ConflictError(
            {
                "code": "username_taken",
                "message": "Já existe uma conta com este nome de utilizador.",
            }
        )
    try:
        user = User.objects.create_user(
            username=username,
            display_name=display_name,
            role=role,
            password=password,
            is_active=True,
        )
    except IntegrityError as error:
        raise ConflictError(
            {
                "code": "username_taken",
                "message": "Já existe uma conta com este nome de utilizador.",
            }
        ) from error
    record_audit(
        actor=actor,
        action=AuditEvent.Action.CREATE,
        entity=user,
        changes={
            "username": [None, user.username],
            "display_name": [None, user.display_name],
            "role": [None, user.role],
            "is_active": [None, user.is_active],
        },
        ip_address=ip_address,
    )
    return user


@transaction.atomic
def update_staff_user(
    *, target: User, actor: User, changes: dict, ip_address: str | None = None
) -> User:
    """ADMIN updates display_name, role or active state; deactivation revokes all sessions.

    Refuses self-lockout and removal of the last active ADMIN, serialized with row locks.
    """
    _require_admin(actor)
    unknown = set(changes) - STAFF_UPDATE_FIELDS
    if unknown:
        raise ValueError(f"Unsupported staff update fields: {sorted(unknown)}")
    if "role" in changes and changes["role"] not in ALLOWED_ROLES:
        raise DomainError({"code": "invalid_role", "message": "Perfil inválido."})

    # Deterministic lock ordering across actor, target, and active ADMINs prevents deadlocks,
    # blocks races where actor loses privileges mid-flight, and keeps at least one active ADMIN.
    locked = list(
        User.objects.select_for_update()
        .filter(Q(id=target.id) | Q(id=actor.id) | Q(role=User.Role.ADMIN, is_active=True))
        .order_by("id")
    )
    by_id = {row.id: row for row in locked}
    fresh_actor = by_id.get(actor.id)
    _require_admin(fresh_actor)
    user = by_id[target.id]
    new_display_name = changes.get("display_name", user.display_name)
    new_role = changes.get("role", user.role)
    new_active = changes.get("is_active", user.is_active)

    if user.id == actor.id and (not new_active or new_role != User.Role.ADMIN):
        raise DomainError(
            {
                "code": "self_modification_forbidden",
                "message": "Não pode desativar nem remover o próprio perfil de administração.",
            }
        )
    loses_admin = (
        user.role == User.Role.ADMIN
        and user.is_active
        and (new_role != User.Role.ADMIN or not new_active)
    )
    if loses_admin:
        other_admins = [
            row
            for row in locked
            if row.id != user.id and row.role == User.Role.ADMIN and row.is_active
        ]
        if not other_admins:
            raise DomainError(
                {
                    "code": "last_admin_required",
                    "message": "Tem de existir pelo menos uma conta de administração ativa.",
                }
            )

    audit_changes: dict[str, list] = {}
    update_fields: list[str] = []
    for field, new_value in (
        ("display_name", new_display_name),
        ("role", new_role),
        ("is_active", new_active),
    ):
        old_value = getattr(user, field)
        if old_value != new_value:
            setattr(user, field, new_value)
            update_fields.append(field)
            audit_changes[field] = [old_value, new_value]

    if not update_fields:
        return user

    if "is_active" in audit_changes and audit_changes["is_active"] == [True, False]:
        user.session_nonce = uuid.uuid4()
        update_fields.append("session_nonce")
        audit_changes["sessions_revoked"] = [False, True]

    user.save(update_fields=update_fields)
    record_audit(
        actor=actor,
        action=AuditEvent.Action.UPDATE,
        entity=user,
        changes=audit_changes,
        ip_address=ip_address,
    )
    return user


@transaction.atomic
def revoke_user_sessions(*, target: User, actor: User, ip_address: str | None = None) -> User:
    """ADMIN immediately revokes every active session of a target staff account."""
    _require_admin(actor)
    user = User.objects.select_for_update().get(id=target.id)
    user.session_nonce = uuid.uuid4()
    user.save(update_fields=["session_nonce"])
    record_audit(
        actor=actor,
        action=AuditEvent.Action.UPDATE,
        entity=user,
        changes={"sessions_revoked": [False, True]},
        ip_address=ip_address,
    )
    return user


class GoogleConnectionAuthorizationRequired(CalendarAuthorizationRequired):
    def __init__(self, grant_version):
        self.grant_version = grant_version
        super().__init__()


@transaction.atomic
def save_google_connection(
    *, actor: User, google_subject: str, account_email: str, refresh_token: str, scopes: str
) -> GoogleCalendarConnection:
    """Persist a server-obtained grant. Never expose this service as a token-taking API."""
    if not all((google_subject, account_email, refresh_token, scopes)):
        raise ValueError("A complete Google grant is required.")
    values = {
        "google_subject": google_subject,
        "account_email": account_email,
        "refresh_token": refresh_token,
        "grant_version": uuid.uuid4(),
        "scopes": scopes,
        "state": GoogleCalendarConnection.State.CONNECTED,
        "connected_at": timezone.now(),
        "last_verified_at": None,
    }
    row, created = GoogleCalendarConnection.objects.select_for_update().get_or_create(
        user=actor,
        defaults=values,
    )
    if not created:
        changed_account = row.google_subject != google_subject
        for field, value in values.items():
            setattr(row, field, value)
        row.save()
        if changed_account:
            row.selected_calendars.all().delete()
    record_audit(
        actor=actor,
        action=AuditEvent.Action.LINK if created else AuditEvent.Action.UPDATE,
        entity=row,
    )
    return row


def begin_google_oauth(*, user: User, session) -> str:
    if settings.INTEGRATIONS != "live" or not all(
        (settings.GOOGLE_CLIENT_ID, settings.GOOGLE_CLIENT_SECRET, settings.GOOGLE_REDIRECT_URI)
    ):
        raise DomainError(
            {
                "code": "calendar_oauth_not_configured",
                "message": "A ligação Google não está configurada.",
            }
        )
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    session["google_calendar_oauth"] = {
        "state": state,
        "verifier": verifier,
        "user_id": str(user.id),
        "started_at": timezone.now().timestamp(),
    }
    return google_oauth.authorization_url(state=state, code_verifier=verifier)


def complete_google_oauth(*, user: User, session, state: str, code: str, error: str) -> str:
    """Consume one session-bound callback and return a safe, fixed UI result code."""
    pending = session.pop("google_calendar_oauth", None)
    if not isinstance(pending, dict):
        return "invalid_state"
    elapsed = timezone.now().timestamp() - pending.get("started_at", 0)
    if (
        not isinstance(state, str)
        or not secrets.compare_digest(state, pending.get("state", ""))
        or pending.get("user_id") != str(user.id)
        or not 0 <= elapsed <= 600
    ):
        return "invalid_state"
    if error:
        return "denied" if error == "access_denied" else "authorization_required"
    if not code:
        return "authorization_required"
    try:
        token = google_oauth.exchange_code(code=code, code_verifier=pending["verifier"])
        scope = token.get("scope", "")
        granted = set(scope.split()) if isinstance(scope, str) else set()
        required = set(google_oauth.SCOPES) - {"email"}
        email_scopes = {"email", "https://www.googleapis.com/auth/userinfo.email"}
        if not required.issubset(granted) or not granted.intersection(email_scopes):
            return "permissions_missing"
        if not token.get("access_token"):
            return "authorization_required"
        if not token.get("refresh_token"):
            return "offline_access_missing"
        identity = google_oauth.fetch_identity(access_token=token["access_token"])
    except ProviderUnavailable:
        return "temporarily_unavailable"
    except (ProviderError, KeyError, TypeError, ValueError):
        return "authorization_required"
    if (
        not identity.get("sub")
        or not identity.get("email")
        or identity.get("email_verified") is not True
    ):
        return "authorization_required"
    save_google_connection(
        actor=user,
        google_subject=identity["sub"],
        account_email=identity["email"],
        refresh_token=token["refresh_token"],
        scopes=token["scope"],
    )
    return "connected"


def available_google_calendars(
    *, user: User, connection: GoogleCalendarConnection | None = None
) -> list[dict]:
    connection = (
        connection
        or GoogleCalendarConnection.objects.filter(
            user=user, state=GoogleCalendarConnection.State.CONNECTED
        ).first()
    )
    if connection is None:
        raise DomainError(
            {"code": "calendar_authorization_required", "message": "Ligue a conta Google."}
        )
    try:
        remote = providers.calendar_for_connection(connection).list_calendars()
    except CalendarAuthorizationRequired as error:
        raise GoogleConnectionAuthorizationRequired(connection.grant_version) from error
    except ProviderError as error:
        raise DomainError(
            {"code": error.code, "message": "Não foi possível ler os calendários Google."}
        ) from error
    selected_rows = list(connection.selected_calendars.all())
    selected = {row.google_calendar_id for row in selected_rows}
    available = [
        {
            "id": item["id"],
            "label": item.get("summary", item["id"])[:120],
            "time_zone": item.get("timeZone", "Europe/Lisbon"),
            "selected": item["id"] in selected,
            "accessible": True,
        }
        for item in remote
        if isinstance(item, dict)
        and item.get("id")
        and item.get("accessRole") in {"reader", "writer", "owner"}
    ]
    accessible_ids = {item["id"] for item in available}
    available.extend(
        {
            "id": row.google_calendar_id,
            "label": row.label,
            "time_zone": row.time_zone,
            "selected": True,
            "accessible": False,
        }
        for row in selected_rows
        if row.google_calendar_id not in accessible_ids
    )
    return available


def mark_google_reconnect_required(*, user: User, grant_version) -> None:
    GoogleCalendarConnection.objects.filter(
        user=user, grant_version=grant_version, state=GoogleCalendarConnection.State.CONNECTED
    ).update(state=GoogleCalendarConnection.State.RECONNECT_REQUIRED)


@transaction.atomic
def select_google_calendars(*, user: User, calendar_ids: list[str]) -> list[dict]:
    connection = (
        GoogleCalendarConnection.objects.select_for_update()
        .filter(user=user, state=GoogleCalendarConnection.State.CONNECTED)
        .first()
    )
    if connection is None:
        raise DomainError(
            {"code": "calendar_authorization_required", "message": "Ligue a conta Google."}
        )
    available = available_google_calendars(user=user, connection=connection)
    by_id = {item["id"]: item for item in available if item["accessible"]}
    if len(calendar_ids) != len(set(calendar_ids)) or not set(calendar_ids).issubset(by_id):
        raise DomainError(
            {"code": "calendar_access_denied", "message": "Escolha calendários a que tem acesso."}
        )
    connection.selected_calendars.exclude(google_calendar_id__in=calendar_ids).delete()
    for identifier in calendar_ids:
        item = by_id[identifier]
        GoogleCalendarSelection.objects.update_or_create(
            connection=connection,
            google_calendar_id=identifier,
            defaults={"label": item["label"], "time_zone": item["time_zone"]},
        )
    return [
        {**item, "selected": item["id"] in calendar_ids} for item in available if item["accessible"]
    ]
