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
