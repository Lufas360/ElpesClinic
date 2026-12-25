"""Migration 0007 finds the request that each person came with, for those from before."""

import uuid
from importlib import import_module

import pytest
from django.db import connection
from django.db.migrations.loader import MigrationLoader

from apps.campaigns.services import submit_lead
from apps.contacts.models import Contact, DuplicateCandidate
from apps.contacts.selectors import get_duplicate
from apps.contacts.services import resolve_duplicate

pytestmark = pytest.mark.django_db


def came(phone):
    return submit_lead(
        source="LANDING_PAGE",
        idempotency_key=str(uuid.uuid4()),
        name="Ana Teste",
        phone=phone,
        email=None,
        privacy_accepted=True,
        marketing_opt_in=False,
        policy_version="1.0",
    ).submission


def test_only_whoever_has_one_request_is_sure_to_have_come_with_it(staff, contact):
    alone, first, second = came("+351910000201"), came("+351910000202"), came("+351910000202")
    pair = get_duplicate(duplicate_id=DuplicateCandidate.objects.get().id)
    resolve_duplicate(
        candidate=pair,
        decision="MERGED",
        keep=first.contact_id,
        expected_version=pair.version,
        actor=staff,
    )
    Contact.objects.update(first_request=None)

    name = "0007_contact_first_request"
    then = MigrationLoader(connection).project_state([("contacts", name)]).apps
    import_module(f"apps.contacts.migrations.{name}").find_first_requests(then, None)

    assert dict(Contact.objects.values_list("id", "first_request")) == {
        alone.contact_id: alone.id,
        first.contact_id: None,  # two requests by now
        second.contact_id: None,
        contact.id: None,  # made by staff
    }
