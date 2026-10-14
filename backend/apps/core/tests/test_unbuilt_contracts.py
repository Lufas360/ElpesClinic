"""Every contract that is still a stub raises NotImplementedError, which the API answers 501.

UNBUILT is maintained by hand: building a contract means removing it here in the same PR, and a
stub can't silently become a no-op, because the list and the code are checked against each other.
"""

import importlib
import inspect

import pytest

from apps.core.tests.test_contracts import DOMAIN_APPS, public_functions

UNBUILT = [
    "apps.campaigns.selectors.campaign_summary",
    "apps.campaigns.selectors.submissions_to_review",
    "apps.campaigns.services.process_meta_lead",
    "apps.contacts.selectors.find_by_phone",
    "apps.contacts.selectors.open_duplicates",
    "apps.contacts.selectors.search_contacts",
    "apps.contacts.services.anonymize_contact",
    "apps.contacts.services.create_contact",
    "apps.contacts.services.detect_duplicates",
    "apps.contacts.services.record_consent",
    "apps.contacts.services.resolve_duplicate",
    "apps.contacts.services.reveal_citizen_card",
    "apps.contacts.services.update_contact",
    "apps.journey.selectors.board",
    "apps.journey.selectors.card_history",
    "apps.journey.selectors.due_follow_ups",
    "apps.journey.services.add_note",
    "apps.journey.services.apply_attendance",
    "apps.journey.services.assign_owner",
    "apps.journey.services.complete_follow_up",
    "apps.journey.services.create_follow_up",
    "apps.journey.services.move_card",
    "apps.journey.services.set_service_of_interest",
    "apps.messaging.selectors.conversation_messages",
    "apps.messaging.selectors.identities_to_review",
    "apps.messaging.selectors.inbox",
    "apps.messaging.selectors.unread_count",
    "apps.messaging.services.classify_reply",
    "apps.messaging.services.link_identity",
    "apps.messaging.services.mark_read",
    "apps.messaging.services.process_webhook",
    "apps.messaging.services.send_message",
    "apps.messaging.services.store_webhook",
    "apps.messaging.services.unlink_identity",
    "apps.scheduling.selectors.agenda",
    "apps.scheduling.selectors.contact_appointments",
    "apps.scheduling.services.book_appointment",
    "apps.scheduling.services.cancel_appointment",
    "apps.scheduling.services.dispatch_notification",
    "apps.scheduling.services.expire_past_appointments",
    "apps.scheduling.services.record_attendance",
    "apps.scheduling.services.reschedule_appointment",
    "apps.scheduling.services.sync_calendar",
]


def resolve(path):
    module, name = path.rsplit(".", 1)
    return getattr(importlib.import_module(module), name)


@pytest.mark.parametrize("path", UNBUILT)
def test_unbuilt_contracts_raise_not_implemented(path):
    fn = resolve(path)
    required = {
        p.name: None
        for p in inspect.signature(fn).parameters.values()
        if p.default is inspect.Parameter.empty
    }
    with pytest.raises(NotImplementedError):
        fn(**required)


def test_every_stub_is_listed():
    stubs = {
        f"{module}.{name}"
        for module in [f"apps.{a}.{m}" for a in DOMAIN_APPS for m in ("services", "selectors")]
        for name, fn in public_functions(module)
        if "NotImplementedError" in inspect.getsource(fn)
    }
    assert stubs == set(UNBUILT)
