"""The layout rules of ADR 0001, checked so new code can't drift from them (R-ARCH-LAYERS)."""

import importlib
import inspect
from pathlib import Path

import pytest

DOMAIN_APPS = ["contacts", "journey", "scheduling", "messaging", "campaigns"]
APPS_DIR = Path(__file__).resolve().parents[2]


def public_functions(module_name):
    module = importlib.import_module(module_name)
    return [
        (name, fn)
        for name, fn in inspect.getmembers(module, inspect.isfunction)
        if fn.__module__ == module.__name__ and not name.startswith("_")
    ]


@pytest.mark.parametrize("app", DOMAIN_APPS)
def test_every_domain_app_has_the_standard_files(app):
    for name in [
        "models.py",
        "services.py",
        "selectors.py",
        "tasks.py",
        "api/__init__.py",
        "tests",
    ]:
        assert (APPS_DIR / app / name).exists(), f"apps/{app}/{name} is missing"


@pytest.mark.parametrize(
    "module", [f"apps.{a}.{m}" for a in DOMAIN_APPS for m in ("services", "selectors")]
)
def test_service_and_selector_functions_are_keyword_only_and_documented_when_writing(module):
    for name, fn in public_functions(module):
        params = inspect.signature(fn).parameters.values()
        positional = [p.name for p in params if p.kind is not p.KEYWORD_ONLY]
        assert not positional, f"{module}.{name} takes positional arguments: {positional}"
        if module.endswith("services"):
            assert fn.__doc__, f"{module}.{name} needs a docstring stating its rule"


def test_api_views_never_touch_the_orm_directly():
    """Views call services and selectors only (R-ARCH-LAYERS)."""
    for views in APPS_DIR.glob("*/api/views.py"):
        source = views.read_text()
        assert ".objects" not in source, f"{views.relative_to(APPS_DIR)} queries models directly"
        assert ".save(" not in source, f"{views.relative_to(APPS_DIR)} saves models directly"
