from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

# Fictional staff only (R-PII). Each is created once; running again changes nothing.
DEV_STAFF = [
    {"username": "rececao", "display_name": "Equipa Receção", "role": "STAFF"},
    {"username": "direcao", "display_name": "Direção Clínica", "role": "ADMIN"},
]


class Command(BaseCommand):
    help = "Load fictional development data. Idempotent. Refuses to run in production."

    def handle(self, *args, **options):
        if settings.APP_ENV == "production":
            raise CommandError("seed_dev never runs in production.")

        User = get_user_model()
        for staff in DEV_STAFF:
            user, created = User.objects.get_or_create(
                username=staff["username"],
                defaults={"display_name": staff["display_name"], "role": staff["role"]},
            )
            if created:
                user.set_unusable_password()
                user.save(update_fields=["password"])
        self.stdout.write(f"Development staff ready: {', '.join(s['username'] for s in DEV_STAFF)}")
