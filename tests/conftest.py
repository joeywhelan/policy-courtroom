"""--policy-version runs the rules tests, unedited, against a proposed policy change.

    uv run pytest tests/test_rules.py --policy-version relaxed-contract
"""

from policy_courtroom import rules


def pytest_addoption(parser):
    """Add --policy-version to pytest's options."""
    parser.addoption("--policy-version", default="v1", choices=rules.VERSIONS,
                     help="The policy version rules.py uses (see assets/changes/).")


def pytest_configure(config):
    """Set the version rules.py uses before any test runs."""
    rules.VERSION = config.getoption("--policy-version")
