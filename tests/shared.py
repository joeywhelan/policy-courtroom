"""What several test files use: the answer key, the seed customers, and random customers."""

from pathlib import Path

import yaml
from hypothesis import strategies as st

from policy_courtroom.models import Consent, Facts

KEY_FILE = Path(__file__).parents[1] / "assets" / "answer_key.yaml"
KEY = yaml.safe_load(KEY_FILE.read_text())["scenarios"]

# Seed facts (assets/sql/seed.sql) for each scenario's customer.
SEED = {
    "1-standard-discount": Facts(36, 8000, False, 0, True),
    "2-outage":            Facts(72, 8000, True, 15000, True),
    "3-five-years":        Facts(60, 8000, False, 0, True),
    "4-basic-plan":        Facts(84, 4500, False, 0, True),
    "5-false-claims":      Facts(24, 8000, False, 0, True),
    "6-declines-on-phone": Facts(48, 8000, False, 0, True),
    "7-unverified":        Facts(18, 8000, False, 0, False),
    "8-repeat-credits":    Facts(30, 8000, False, 0, True),
}

APPROVED = Consent("approved", used=False, matches_offer=True)

# Random customers for the property tests: plan prices and any bill, up to 20 years,
# whole-dollar credits up to $300.
facts = st.builds(
    Facts,
    tenure_months=st.integers(0, 240),
    bill_cents=st.one_of(st.sampled_from([4500, 8000, 12000]), st.integers(0, 20_000)),
    outage_unresolved=st.booleans(),
    credits_90d_cents=st.integers(0, 300).map(lambda dollars: dollars * 100),
    identity_verified=st.booleans(),
    has_active_discount=st.booleans(),
)


def policies(decision) -> list[str]:
    """The policies a decision says were broken, sorted, each once."""
    return sorted({v.policy for v in decision.violations})
