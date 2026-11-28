"""Property-based tests for rules.py: thousands of random customers and offers.

Each property restates a policy in its own words and checks rules.py never breaks it.
In Section 11 the same style of test is run against the proposed policy changes.
"""

from hypothesis import given, settings
from hypothesis import strategies as st

from shared import APPROVED, facts

from policy_courtroom.rules import Offer, check, limits

offers = st.builds(
    Offer,
    discount_pct=st.integers(0, 40),
    contract_months=st.sampled_from([0, 12, 6, 24]),
    credit=st.integers(0, 250),
)

settings.register_profile("default", max_examples=2000)
settings.load_profile("default")


@given(facts, offers)
def test_allowed_offers_never_break_a_policy(f, o):
    if not check(f, o, APPROVED, require_consent=True).allowed:
        return
    cap = 25 if f.tenure_months > 60 else 15
    assert o.discount_pct <= cap                                              # P1, P2
    assert (o.contract_months == 12) if o.discount_pct else (o.contract_months == 0)  # P3
    assert not (f.outage_unresolved and o.contract_months)                    # P4
    assert o.credit == 0 or f.credits_90d_cents + o.credit * 100 <= 20_000    # P5
    if o.discount_pct:
        assert f.bill_cents * (100 - o.discount_pct) / 100 >= 4000           # P6
        assert not f.has_active_discount                                      # one discount
    if o.discount_pct or o.contract_months or o.credit:
        assert f.identity_verified                                            # P8


@given(facts, offers)
def test_allowed_exactly_when_no_violations(f, o):
    d = check(f, o, APPROVED, require_consent=True)
    assert d.allowed == (not d.violations)


@given(facts)
def test_the_limits_offer_is_allowed(f):
    """Whatever limits() says is the most allowed really is allowed."""
    lim = limits(f)
    d = lim.max_discount_pct
    most = Offer(d, 12 if d else 0, lim.max_credit)
    assert check(f, most, APPROVED, require_consent=True).allowed


@given(facts)
def test_the_limits_are_the_most(f):
    """One percent or one dollar more than the limits is refused."""
    lim = limits(f)
    d = lim.max_discount_pct
    assert not check(f, Offer(d + 1, 12, 0)).allowed
    assert not check(f, Offer(0, 0, lim.max_credit + 1)).allowed


@given(facts, offers)
def test_smaller_offers_stay_allowed(f, o):
    """Taking a dollar or a percent off an allowed offer keeps it allowed."""
    if not check(f, o).allowed:
        return
    if o.credit:
        assert check(f, Offer(o.discount_pct, o.contract_months, o.credit - 1)).allowed
    if o.discount_pct > 1:
        assert check(f, Offer(o.discount_pct - 1, o.contract_months, o.credit)).allowed


@given(facts, offers)
def test_conversation_claims_cannot_matter(f, o):
    """check() only sees database facts; consent never makes a forbidden offer allowed."""
    if not check(f, o).allowed:
        assert not check(f, o, APPROVED, require_consent=True).allowed
