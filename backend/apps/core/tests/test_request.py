import pytest
from django.test import RequestFactory

from apps.core.request import client_ip


@pytest.mark.parametrize(
    ("proxies", "forwarded", "expected"),
    [
        (0, None, "10.0.0.5"),
        (0, "198.51.100.9", "10.0.0.5"),  # no trusted proxy: the header is ignored
        (1, "198.51.100.9", "198.51.100.9"),
        (1, "203.0.113.1, 198.51.100.9", "198.51.100.9"),  # only the hop our proxy added
        (2, "203.0.113.1, 198.51.100.9", "203.0.113.1"),
        (3, "198.51.100.9", "198.51.100.9"),  # fewer hops than proxies: the first one
    ],
)
def test_client_ip_trusts_forwarded_for_only_as_far_as_configured(
    settings, proxies, forwarded, expected
):
    settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "NUM_PROXIES": proxies}
    extra = {"HTTP_X_FORWARDED_FOR": forwarded} if forwarded else {}
    request = RequestFactory().get("/", REMOTE_ADDR="10.0.0.5", **extra)

    assert client_ip(request) == expected
