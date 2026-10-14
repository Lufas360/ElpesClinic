import os
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[3]


def test_every_model_change_has_its_migration():
    """Spec case 5: a model change without its migration fails the gate (R-ARCH-DATA).

    Runs in a fresh process so test-only models registered by other tests don't count.
    """
    result = subprocess.run(
        [sys.executable, "manage.py", "makemigrations", "--check", "--dry-run"],
        cwd=BACKEND,
        env=os.environ,  # pytest-django exports the test settings module
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"Models and migrations disagree:\n{result.stdout}"
