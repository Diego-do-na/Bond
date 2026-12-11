import importlib

import pytest

PACKAGES = [
    "bond",
    "bond.core",
    "bond.ingest",
    "bond.privacy",
    "bond.leaks",
    "bond.actions",
    "bond.replace",
    "bond.replace.examples",
    "bond.agents",
    "bond.api",
    "host",
]


@pytest.mark.parametrize("name", PACKAGES)
def test_package_imports(name):
    assert importlib.import_module(name) is not None
