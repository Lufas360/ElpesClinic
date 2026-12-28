from datetime import UTC, datetime

import pytest
import time_machine
from django.contrib.auth import get_user_model

# R-TIME: every test runs on a clock frozen at the reference instant.
REFERENCE_NOW = datetime(2026, 9, 24, 9, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def frozen_clock():
    with time_machine.travel(REFERENCE_NOW, tick=False):
        yield


@pytest.fixture
def staff(db):
    return get_user_model().objects.create_user(username="rececao", display_name="Equipa Receção")


@pytest.fixture
def staff_client(client, staff):
    client.force_login(staff)
    return client


@pytest.fixture
def admin(db):
    return get_user_model().objects.create_user(username="direcao", role="ADMIN")


@pytest.fixture
def admin_client(client, admin):
    client.force_login(admin)
    return client


@pytest.fixture
def contact(db):
    from apps.contacts.models import Contact
    from apps.journey.models import JourneyCard

    contact = Contact.objects.create(
        display_name="Ana Teste", source="MANUAL", phone="+351910000001", citizen_card="0000"
    )
    JourneyCard.objects.create(contact=contact)
    return contact
