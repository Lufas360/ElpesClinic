from django.utils import timezone

from conftest import REFERENCE_NOW


def test_tests_run_on_the_reference_clock():
    assert timezone.now() == REFERENCE_NOW
