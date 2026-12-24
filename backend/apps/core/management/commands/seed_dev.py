"""Fictional development data (R-PII): staff, services, campaigns, contacts in every stage,
appointments, conversations and follow-ups. Idempotent; refuses to run in production.

Contacts go through contacts.services.create_contact like real ones. The other rows are written
directly because their services are still contracts (TEE-56, TEE-57, TEE-58); a development-only
command may do that (ADR 0001). Every stage change and appointment still gets its history row.
"""

import uuid
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.campaigns.models import Campaign
from apps.contacts.models import Contact
from apps.contacts.services import create_contact
from apps.journey.models import ClinicService, FollowUp, Note, StageHistory
from apps.messaging.models import ChannelAccount, ChannelIdentity, Conversation, Message
from apps.scheduling.models import Appointment, AppointmentHistory, Calendar

LISBON = ZoneInfo("Europe/Lisbon")
DEV_STAFF = [
    {"username": "rececao", "display_name": "Equipa Receção", "role": "STAFF"},
    {"username": "direcao", "display_name": "Direção Clínica", "role": "ADMIN"},
]
SERVICES = [
    ("avaliacao", "Consulta de avaliação"),
    ("harmonizacao", "Harmonização facial"),
    ("laser", "Depilação a laser"),
    ("pele", "Tratamento de pele"),
]
ACCOUNTS = [
    ("WHATSAPP", "WhatsApp da receção"),
    ("INSTAGRAM", "Instagram"),
    ("MESSENGER", "Facebook"),
]
# name, stage, source, service code. Every name and number here is invented.
CONTACTS = [
    ("Ana Ribeiro", "NOVO_CONTACTO", "LANDING_PAGE", "avaliacao"),
    ("Bruno Matos", "NOVO_CONTACTO", "WHATSAPP", "laser"),
    ("Carla Nunes", "NOVO_CONTACTO", "INSTAGRAM", "pele"),
    ("Diogo Faria", "PENDENCIA", "WEBSITE_FORM", "avaliacao"),
    ("Elisa Cabral", "PENDENCIA", "MESSENGER", "harmonizacao"),
    ("Filipe Leal", "ACOMPANHAMENTO", "LANDING_PAGE", "laser"),
    ("Gabriela Sousa", "ACOMPANHAMENTO", "MANUAL", "pele"),
    ("Hugo Pinto", "PRIMEIRA_CONSULTA_MARCADA", "WHATSAPP", "avaliacao"),
    ("Inês Duarte", "PRIMEIRA_CONSULTA_MARCADA", "LANDING_PAGE", "harmonizacao"),
    ("João Teixeira", "FALTOU", "WEBSITE_FORM", "avaliacao"),
    ("Leonor Vaz", "REALIZADA", "INSTAGRAM", "pele"),
    ("Miguel Rocha", "DESISTIU", "LANDING_PAGE", "laser"),
]
# How staff would have walked each card there; attendance steps follow the appointment (RF-11).
PATHS = {
    "NOVO_CONTACTO": [],
    "PENDENCIA": ["PENDENCIA"],
    "ACOMPANHAMENTO": ["ACOMPANHAMENTO"],
    "PRIMEIRA_CONSULTA_MARCADA": ["PRIMEIRA_CONSULTA_MARCADA"],
    "FALTOU": ["PRIMEIRA_CONSULTA_MARCADA", "FALTOU"],
    "REALIZADA": ["PRIMEIRA_CONSULTA_MARCADA", "REALIZADA"],
    "DESISTIU": ["DESISTIU"],
}
OUTCOMES = {"FALTOU": "NO_SHOW", "REALIZADA": "ATTENDED"}
WITHDRAWAL_REASON = "Preferiu adiar."
MESSAGES = [
    "Olá! Gostava de saber mais sobre a consulta de avaliação.",
    "Bom dia, ainda há vagas para esta semana?",
    "Obrigada pela resposta, vou pensar e digo alguma coisa.",
]


class Command(BaseCommand):
    help = "Load fictional development data. Idempotent. Refuses to run in production."

    def handle(self, *args, **options):
        if settings.APP_ENV == "production":
            raise CommandError("seed_dev never runs in production.")
        staff = self.seed_staff()
        with transaction.atomic():
            reference = self.seed_reference()
            if Contact.objects.exists():
                self.stdout.write("Development data already present; staff and catalog checked.")
                return
            self.seed_contacts(staff["rececao"], reference)
        self.stdout.write(f"Development data loaded: {Contact.objects.count()} fictional contacts.")

    def seed_staff(self):
        User = get_user_model()
        users = {}
        for spec in DEV_STAFF:
            user, created = User.objects.get_or_create(
                username=spec["username"],
                defaults={"display_name": spec["display_name"], "role": spec["role"]},
            )
            if created:
                user.set_unusable_password()
                user.save(update_fields=["password"])
            users[spec["username"]] = user
        return users

    def seed_reference(self):
        """Catalog rows: created once, reused on every later run."""
        services = {
            code: ClinicService.objects.get_or_create(code=code, defaults={"label": label})[0]
            for code, label in SERVICES
        }
        campaign, _ = Campaign.objects.get_or_create(
            source_system="LANDING_PAGE", utm_campaign="outono", defaults={"label": "Outono"}
        )
        ads, _ = Campaign.objects.get_or_create(
            source_system="META",
            external_campaign_id="120210000000000900",
            defaults={"label": "Harmonização no Instagram", "utm_campaign": "harmonizacao"},
        )
        calendar, _ = Calendar.objects.get_or_create(
            google_calendar_id="dev-clinica@example.invalid", defaults={"label": "Clínica"}
        )
        accounts = {
            provider: ChannelAccount.objects.get_or_create(
                provider=provider,
                external_account_id=f"dev-{provider.lower()}",
                defaults={"label": label},
            )[0]
            for provider, label in ACCOUNTS
        }
        return {
            "services": services,
            "campaign": campaign,
            "ads": ads,
            "calendar": calendar,
            "accounts": accounts,
        }

    def seed_contacts(self, reception, reference):
        now = timezone.now().replace(minute=0, second=0, microsecond=0)
        today = timezone.localtime(now, LISBON).date()
        for index, (name, stage, source, service) in enumerate(CONTACTS, start=1):
            campaign = None
            if source == "LANDING_PAGE":  # whoever wants harmonização came from the ad
                campaign = reference["ads" if service == "harmonizacao" else "campaign"]
            contact = create_contact(
                display_name=name,
                source=source,
                phone=f"+3519100001{index:02d}",
                email=f"{name.split()[0].lower()}@exemplo.invalid",
                campaign_id=campaign and campaign.id,
                service_of_interest=reference["services"][service],
                actor=reception,
            )
            appointment = None
            if "PRIMEIRA_CONSULTA_MARCADA" in PATHS[stage]:
                # Office hours in Lisbon: in the past when it has an outcome, upcoming otherwise.
                offset = -(index % 3 + 1) if stage in OUTCOMES else index % 3 + 1
                starts = datetime.combine(
                    today + timedelta(days=offset), time(hour=10 + index % 6), tzinfo=LISBON
                )
                appointment = self.seed_appointment(
                    reference, contact, service, reception, starts, OUTCOMES.get(stage)
                )
            self.walk_card(contact.journey_card, stage, reception, appointment)
            if source in reference["accounts"]:
                last_at = now - timedelta(hours=index)
                self.seed_conversation(reference["accounts"][source], contact, last_at)
            if stage in {"PENDENCIA", "ACOMPANHAMENTO"}:
                FollowUp.objects.create(
                    contact=contact,
                    title="Ligar para confirmar interesse",
                    due_at=now + timedelta(days=index % 3 - 1),
                    owner=reception,
                    created_by=reception,
                    waiting_on="CLINIC",
                )
                Note.objects.create(
                    contact=contact, author=reception, body="Prefere contacto ao fim da tarde."
                )
        # Ana Ribeiro wrote on Instagram too, so staff have a possible duplicate to decide on.
        again = create_contact(
            display_name="Ana R.", source="INSTAGRAM", phone="+351910000101", actor=reception
        )
        self.seed_conversation(reference["accounts"]["INSTAGRAM"], again, now)
        # Someone new wrote, and has no contact yet.
        self.seed_conversation(
            reference["accounts"]["WHATSAPP"], None, now, handle="Rita", number="351910000199"
        )

    def seed_appointment(self, reference, contact, service, actor, starts, outcome):
        appointment = Appointment.objects.create(
            calendar=reference["calendar"],
            contact=contact,
            service=reference["services"][service],
            created_by=actor,
            is_first_consultation=True,
            starts_at=starts,
            ends_at=starts + timedelta(minutes=45),
            client_request_key=uuid.uuid4(),
            # Marked as already synced so no sync job ever pushes fake data to a real calendar.
            google_event_id=f"dev-{uuid.uuid4().hex[:12]}",
            sync_state="SYNCED",
        )
        self.snapshot(appointment, "CREATED", actor)
        if outcome:
            appointment.state, appointment.version = outcome, appointment.version + 1
            appointment.save(update_fields=["state", "version", "updated_at"])
            self.snapshot(appointment, "ATTENDANCE_RECORDED", actor)
        return appointment

    @staticmethod
    def snapshot(appointment, event_type, actor):
        AppointmentHistory.objects.create(
            appointment=appointment,
            appointment_version=appointment.version,
            event_type=event_type,
            starts_at=appointment.starts_at,
            ends_at=appointment.ends_at,
            state=appointment.state,
            actor=actor,
        )

    @staticmethod
    def walk_card(card, stage, actor, appointment):
        """Record every step to `stage` in StageHistory, as staff and RF-11 would."""
        if not PATHS[stage]:
            return
        for step in PATHS[stage]:
            attendance = step in OUTCOMES
            StageHistory.objects.create(
                card=card,
                card_version=card.version + 1,
                from_stage=card.stage,
                to_stage=step,
                source="ATTENDANCE" if attendance else "MANUAL",
                appointment=appointment if attendance else None,
                actor=actor,
                reason=WITHDRAWAL_REASON if step == "DESISTIU" else "",
            )
            card.stage, card.version, card.stage_entered_at = step, card.version + 1, timezone.now()
        card.withdrawal_reason = WITHDRAWAL_REASON if stage == "DESISTIU" else ""
        card.save(
            update_fields=[
                "stage",
                "version",
                "stage_entered_at",
                "withdrawal_reason",
                "updated_at",
            ]
        )

    def seed_conversation(self, account, contact, last_at, *, handle="", number=""):
        identity = ChannelIdentity.objects.create(
            channel_account=account,
            external_identity_id=number or f"dev-{contact.id.hex[:12]}",
            display_handle=handle or contact.display_name,
            contact=contact,
            link_state="LINKED" if contact else "UNLINKED",
            linked_at=last_at if contact else None,
        )
        conversation = Conversation.objects.create(
            channel_identity=identity,
            waiting_on="CLINIC",
            unread_count=1,
            last_message_at=last_at,
            last_inbound_at=last_at,
        )
        for offset, body in enumerate(MESSAGES):
            Message.objects.create(
                conversation=conversation,
                channel_account=account,
                direction="INBOUND",
                state="RECEIVED",
                body=body,
                sent_at=last_at - timedelta(minutes=10 * (2 - offset)),
            )
