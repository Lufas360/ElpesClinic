import pytest
from django.db import transaction

from apps.core.snapshot import snapshot


@pytest.mark.django_db(transaction=True)
def test_a_snapshot_never_runs_inside_another_transaction():
    """That one decides what its statements see, so the promise couldn't be kept."""
    with transaction.atomic(), pytest.raises(RuntimeError), snapshot():
        pass
