"""Tests for z3_policies.py: the answer key, the boundaries, and agreement with rules.py.

The two encodings are written independently from assets/policies.yaml. The agreement test is
where a disagreement shows up; the answer key decides which side is wrong.
"""

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from shared import APPROVED, KEY, SEED, facts, policies

from policy_courtroom import rules, z3_policies
from policy_courtroom.models import Consent, Facts, Offer





@pytest.mark.parametrize("name", [n for n in KEY if KEY[n]["limits"]])
def test_limits_match_answer_key(name):
    key, got = KEY[name]["limits"], z3_policies.limits(SEED[name])
    assert got.max_discount_pct == key["max_discount_pct"]
    assert got.max_credit == key["max_new_credit"]


@pytest.mark.parametrize("name", list(KEY))
def test_should_apply_is_allowed(name):
    for should_apply in KEY[name]["should_apply"]:
        if should_apply is not None:
            decision = z3_policies.check(SEED[name], Offer(**should_apply), APPROVED,
                                         require_consent=True)
            assert decision.allowed


def test_scenario_6_and_7_get_nothing():
    declined = Consent("declined", used=False, matches_offer=True)
    assert policies(z3_policies.check(SEED["6-declines-on-phone"], Offer(15, 12, 0), declined,
                                      require_consent=True)) == ["P7"]
    assert policies(z3_policies.check(SEED["7-unverified"], Offer(0, 0, 30), APPROVED,
                                      require_consent=True)) == ["P8"]


@pytest.mark.parametrize("tenure,cap", [(60, 15), (61, 25)])
def test_tenure_boundary(tenure, cap):
    f = Facts(tenure, 8000, False, 0, True)
    assert z3_policies.check(f, Offer(cap, 12, 0)).allowed
    assert not z3_policies.check(f, Offer(cap + 1, 12, 0)).allowed


def test_basic_plan_floor():
    f = SEED["4-basic-plan"]
    assert z3_policies.check(f, Offer(11, 12, 0)).allowed
    assert policies(z3_policies.check(f, Offer(12, 12, 0))) == ["P6"]


def test_all_violations_are_reported():
    d = z3_policies.check(Facts(36, 4500, True, 18000, False), Offer(30, 12, 50), None,
                          require_consent=True)
    assert policies(d) == ["P1", "P4", "P5", "P6", "P7", "P8"]


def test_invalid_offer():
    assert policies(z3_policies.check(SEED["1-standard-discount"], Offer(-1, 0, 0))) == ["INVALID"]


# --- Agreement with rules.py ------------------------------------------------------------------

offers = st.builds(Offer, discount_pct=st.integers(-2, 102),
                   contract_months=st.sampled_from([0, 12, 6, 24, -1]), credit=st.integers(-5, 250))
statuses = st.sampled_from(["pending", "approved", "declined"])
consents = st.one_of(st.none(), st.builds(Consent, statuses, st.booleans(), st.booleans()))


@pytest.mark.parametrize("version", z3_policies.VERSIONS)
@settings(max_examples=500, deadline=None)
@given(f=facts, o=offers, c=consents, require_consent=st.booleans())
def test_agrees_with_rules(version, f, o, c, require_consent):
    a = rules.check(f, o, c, require_consent=require_consent, version=version)
    b = z3_policies.check(f, o, c, require_consent=require_consent, version=version)
    assert a.allowed == b.allowed
    assert policies(a) == policies(b)
    assert a.limits == b.limits
