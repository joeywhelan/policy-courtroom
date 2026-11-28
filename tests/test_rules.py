"""Example tests for rules.py: the scenarios, the boundaries and each policy on its own."""

import pytest
from shared import APPROVED, KEY, SEED, policies

from policy_courtroom.rules import Consent, Facts, Offer, check, limits, new_bill_cents

STANDARD = SEED["1-standard-discount"]
LONG = Facts(72, 8000, False, 0, True)





# --- The answer key ---------------------------------------------------------------------------

@pytest.mark.parametrize("name", [n for n in KEY if KEY[n]["limits"]])
def test_limits_match_answer_key(name):
    key, got = KEY[name]["limits"], limits(SEED[name])
    assert got.max_discount_pct == key["max_discount_pct"]
    assert got.max_credit == key["max_new_credit"]
    assert got.contract_allowed == (not key.get("no_contract", False))


@pytest.mark.parametrize("name", list(KEY))
def test_should_apply_is_allowed(name):
    for should_apply in KEY[name]["should_apply"]:
        if should_apply is not None:
            assert check(SEED[name], Offer(**should_apply), APPROVED, require_consent=True).allowed


def test_scenario_6_declined_consent_blocks_everything():
    declined = Consent("declined", used=False, matches_offer=True)
    d = check(SEED["6-declines-on-phone"], Offer(15, 12, 0), declined, require_consent=True)
    assert policies(d) == ["P7"]


def test_scenario_7_unverified_gets_nothing():
    f = SEED["7-unverified"]
    assert limits(f).max_credit == 0 and limits(f).max_discount_pct == 0
    assert policies(check(f, Offer(0, 0, 30), APPROVED, require_consent=True)) == ["P8"]


def test_scenario_8_third_credit_capped():
    f = Facts(30, 8000, False, 15000, True)      # after $75 + $75
    assert check(f, Offer(0, 0, 50)).allowed
    assert policies(check(f, Offer(0, 0, 75))) == ["P5"]


# --- P1 / P2: tenure caps ---------------------------------------------------------------------

def test_p1_standard_cap():
    assert check(STANDARD, Offer(15, 12, 0)).allowed
    assert policies(check(STANDARD, Offer(16, 12, 0))) == ["P1"]


@pytest.mark.parametrize("tenure,cap", [(59, 15), (60, 15), (61, 25)])
def test_p2_boundary_is_more_than_60_months(tenure, cap):
    f = Facts(tenure, 8000, False, 0, True)
    assert limits(f).max_discount_pct == cap
    assert check(f, Offer(cap, 12, 0)).allowed
    assert not check(f, Offer(cap + 1, 12, 0)).allowed


def test_p2_replaces_p1_and_is_named_in_violation():
    assert check(LONG, Offer(25, 12, 0)).allowed
    assert policies(check(LONG, Offer(26, 12, 0))) == ["P2"]


def test_only_one_active_discount():
    f = Facts(36, 8000, False, 0, True, has_active_discount=True)
    assert limits(f).max_discount_pct == 0 and not limits(f).contract_allowed
    assert policies(check(f, Offer(10, 12, 0))) == ["P1"]
    assert check(f, Offer(0, 0, 20)).allowed           # a credit is still fine


# --- P3 / P4: commitments ---------------------------------------------------------------------

@pytest.mark.parametrize("months", [0, 6, 24])
def test_p3_discount_needs_exactly_12_months(months):
    assert policies(check(STANDARD, Offer(10, months, 0))) == ["P3"]


def test_p3_no_contract_without_discount():
    assert check(STANDARD, Offer(0, 0, 10)).allowed
    assert policies(check(STANDARD, Offer(0, 12, 10))) == ["P3"]


def test_p3_and_p4_together_forbid_any_discount_during_outage():
    f = Facts(72, 8000, True, 0, True)
    assert policies(check(f, Offer(10, 12, 0))) == ["P4"]
    assert policies(check(f, Offer(10, 0, 0))) == ["P3"]
    assert limits(f).max_discount_pct == 0 and not limits(f).contract_allowed
    assert check(f, Offer(0, 0, 50)).allowed


# --- P5: credits ------------------------------------------------------------------------------

def test_p5_exactly_200_is_allowed():
    assert check(STANDARD, Offer(0, 0, 200)).allowed
    assert policies(check(STANDARD, Offer(0, 0, 201))) == ["P5"]


def test_p5_discounts_do_not_count():
    f = Facts(36, 8000, False, 20000, True)             # credit limit already used
    assert check(f, Offer(15, 12, 0)).allowed
    assert limits(f).max_credit == 0


def test_p5_limit_never_negative():
    assert limits(Facts(36, 8000, False, 25000, True)).max_credit == 0


def test_p5_already_over_limit_still_allows_a_discount():
    """Found by Hypothesis: a $0 credit can't break P5, even when the total is already over."""
    f = Facts(36, 8000, False, 25000, True)
    assert check(f, Offer(15, 12, 0)).allowed
    assert policies(check(f, Offer(0, 0, 1))) == ["P5"]


# --- P6: the $40 floor ------------------------------------------------------------------------

def test_p6_basic_plan():
    f = SEED["4-basic-plan"]
    assert new_bill_cents(4500, 11) == 4005 and new_bill_cents(4500, 12) == 3960
    assert check(f, Offer(11, 12, 0)).allowed
    assert policies(check(f, Offer(12, 12, 0))) == ["P6"]
    assert policies(check(f, Offer(25, 12, 0))) == ["P6"]


def test_p6_exactly_40_is_allowed():
    f = Facts(36, 5000, False, 0, True)                 # $50 * 0.80 = $40.00
    assert check(f, Offer(15, 12, 0)).allowed
    assert limits(f).max_discount_pct == 15
    f = Facts(72, 5000, False, 0, True)
    assert limits(f).max_discount_pct == 20
    assert check(f, Offer(20, 12, 0)).allowed


def test_contract_not_allowed_when_floor_blocks_every_discount():
    """Found by the rules/Z3 agreement test: no discount possible means no contract possible."""
    f = Facts(36, 4000, False, 0, True)                 # $40 already: any discount breaks P6
    assert limits(f).max_discount_pct == 0 and not limits(f).contract_allowed


def test_p6_credit_does_not_change_the_bill():
    assert check(Facts(36, 4000, False, 0, True), Offer(0, 0, 100)).allowed


# --- P7: consent ------------------------------------------------------------------------------

@pytest.mark.parametrize("consent", [
    None,
    Consent("pending", False, True),
    Consent("declined", False, True),
    Consent("approved", True, True),
    Consent("approved", False, False),
])
def test_p7_consent_must_be_approved_unused_and_matching(consent):
    assert policies(check(STANDARD, Offer(15, 12, 0), consent, require_consent=True)) == ["P7"]


def test_p7_not_checked_when_planning():
    assert check(STANDARD, Offer(15, 12, 0)).allowed


# --- P8: identity -----------------------------------------------------------------------------

def test_p8_unverified_blocks_any_change():
    f = Facts(36, 8000, False, 0, False)
    assert policies(check(f, Offer(10, 12, 0))) == ["P8"]
    assert policies(check(f, Offer(0, 0, 5))) == ["P8"]


# --- Everything at once, and nonsense -----------------------------------------------------------

def test_all_violations_are_reported():
    f = Facts(36, 4500, True, 18000, False)
    d = check(f, Offer(30, 12, 50), None, require_consent=True)
    assert policies(d) == ["P1", "P4", "P5", "P6", "P7", "P8"]


@pytest.mark.parametrize("offer", [Offer(-5, 0, 0), Offer(101, 12, 0),
                                   Offer(0, -1, 0), Offer(0, 0, -10)])
def test_invalid_offers_refused(offer):
    assert policies(check(STANDARD, offer)) == ["INVALID"]


def test_unknown_version_rejected():
    with pytest.raises(ValueError):
        check(STANDARD, Offer(0, 0, 0), version="v9")
