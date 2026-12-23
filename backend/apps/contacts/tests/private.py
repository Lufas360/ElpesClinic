"""Check that personal data stays in the database."""

from contextlib import contextmanager

from django.db import connection
from django.test.utils import CaptureQueriesContext


@contextmanager
def citizen_card_unread():
    """Fails when a query in this block fetches a citizen card number (RNF-09)."""
    with CaptureQueriesContext(connection) as queries:
        yield
    column = '."citizen_card"'
    for query in queries:
        if query["sql"].startswith("SELECT"):  # a merge copies it without fetching it
            assert column not in query["sql"].replace(f"{column} IS NOT NULL", ""), query["sql"]
