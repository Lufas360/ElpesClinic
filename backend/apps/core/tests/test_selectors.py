import pytest

from apps.campaigns.models import Campaign
from apps.campaigns.selectors import active_campaigns
from apps.journey.models import ClinicService
from apps.journey.selectors import active_services
from apps.scheduling.models import Calendar
from apps.scheduling.selectors import active_calendars

pytestmark = pytest.mark.django_db


def test_active_selectors_skip_inactive_rows_and_sort_by_label():
    for label, active in [("Zeta", True), ("Alfa", True), ("Antigo", False)]:
        ClinicService.objects.create(code=label.lower(), label=label, is_active=active)
        Calendar.objects.create(google_calendar_id=label, label=label, is_active=active)
        Campaign.objects.create(source_system="META", label=label, is_active=active)

    for selector in (active_services, active_calendars, active_campaigns):
        assert [row.label for row in selector()] == ["Alfa", "Zeta"]
