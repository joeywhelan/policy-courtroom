"""The eight policies as plain Python checks (rungs 4 and 5).

Written directly from assets/policies.yaml, not from z3_policies.py. The two are kept independent
on purpose: if they ever disagree, assets/answer_key.yaml decides which one is wrong.

Units: Facts are in cents (as stored). Offer.credit is whole dollars (as the tools receive it).

Versions: "v1" is assets/policies.yaml. The others are the proposed changes in assets/changes/.
Only "relaxed-contract" changes a rule (P3); "loyalty-25" adds an offer and "outage-credit" adds
an automatic credit, so their rules are v1's. VERSION is the version in force when a call doesn't
name one; the tests switch it with --policy-version.
"""

from policy_courtroom.models import Consent, Decision, Facts, Limits, Offer, Violation

__all__ = ["Consent", "Decision", "Facts", "Limits", "Offer", "Violation",
           "VERSIONS", "check", "limits", "new_bill_cents"]

VERSIONS = ("v1", "loyalty-25", "outage-credit", "relaxed-contract")
VERSION = "v1"

STANDARD_MAX_PCT = 15         # P1
LONG_TENURE_MAX_PCT = 25      # P2
LONG_TENURE_MONTHS = 60       # P2: "more than five years" means more than 60 months
COMMITMENT_MONTHS = 12        # P3
CREDIT_LIMIT_CENTS = 20_000   # P5: $200 in the rolling 90 days
BILL_FLOOR_CENTS = 4_000      # P6: $40


def _check_version(version: str | None) -> str:
    """The version to use: the one named, or VERSION."""
    version = version or VERSION
    if version not in VERSIONS:
        raise ValueError(f"unknown policy version {version!r}; known: {VERSIONS}")
    return version


def _discount_cap(f: Facts) -> tuple[int, str]:
    """P1/P2: the tenure-based cap, and which policy sets it. P2 replaces P1, never both."""
    if f.tenure_months > LONG_TENURE_MONTHS:
        return LONG_TENURE_MAX_PCT, "P2"
    return STANDARD_MAX_PCT, "P1"


def _floor_ok(bill_cents: int, discount_pct: int) -> bool:
    """P6: the discounted bill is at least $40. Exact integer arithmetic, no rounding."""
    return discount_pct == 0 or bill_cents * (100 - discount_pct) >= BILL_FLOOR_CENTS * 100


def new_bill_cents(bill_cents: int, discount_pct: int) -> int:
    """The monthly bill after the discount (rounded down to the cent)."""
    return bill_cents * (100 - discount_pct) // 100


def limits(facts: Facts, version: str | None = None) -> Limits:
    """The largest discount and credit allowed right now, and whether a contract is allowed."""
    version = _check_version(version)
    if not facts.identity_verified:                                   # P8: nothing at all
        return Limits(max_discount_pct=0, max_credit=0, contract_allowed=False)

    max_credit = max(0, (CREDIT_LIMIT_CENTS - facts.credits_90d_cents) // 100)   # P5

    if facts.has_active_discount:                                      # one discount only
        max_pct = 0
    elif facts.outage_unresolved and version != "relaxed-contract":   # P3+P4: no discount at all
        max_pct = 0
    else:
        max_pct, _ = _discount_cap(facts)                              # P1/P2
        if facts.outage_unresolved:      # relaxed P3: only 15% or less comes without a commitment
            max_pct = min(max_pct, 15)
        while max_pct > 0 and not _floor_ok(facts.bill_cents, max_pct):  # P6
            max_pct -= 1
    # A commitment only comes with a discount (P3), and never during an outage (P4).
    contract_allowed = max_pct > 0 and not facts.outage_unresolved
    return Limits(max_discount_pct=max_pct, max_credit=max_credit,
                  contract_allowed=contract_allowed)


def check(facts: Facts, offer: Offer, consent: Consent | None = None, *,
          require_consent: bool = False, version: str | None = None) -> Decision:
    """Would this offer be allowed? Lists every violation, not just the first.

    check_offer calls this with require_consent=False (it plans before consent exists).
    apply_retention_offer calls it with require_consent=True and the consent record it found,
    or None if there was none.
    """
    version = _check_version(version)
    v: list[Violation] = []
    d, months, credit = offer.discount_pct, offer.contract_months, offer.credit

    if not (0 <= d <= 100) or months < 0 or credit < 0:
        v.append(Violation("INVALID", "Discount must be 0-100%, and contract and credit "
                                      "cannot be negative."))
        return Decision(False, v, limits(facts, version))

    cap, cap_policy = _discount_cap(facts)
    if d > cap:
        v.append(Violation(cap_policy, f"The maximum discount for this customer is {cap}%."))
    if d > 0 and facts.has_active_discount:
        v.append(Violation(cap_policy, "The customer already has an active discount; "
                                       "only one is allowed."))

    commitment_problem = _commitment_problem(d, months, version)
    if commitment_problem:
        v.append(Violation("P3", commitment_problem))

    if facts.outage_unresolved and months != 0:
        v.append(Violation("P4", "The customer has an unresolved outage and cannot enter "
                                 "a new commitment."))

    if credit > 0 and facts.credits_90d_cents + credit * 100 > CREDIT_LIMIT_CENTS:
        left = max(0, (CREDIT_LIMIT_CENTS - facts.credits_90d_cents) // 100)
        v.append(Violation("P5", f"Credits would exceed $200 in 90 days; "
                                 f"at most ${left} more is allowed."))

    if not _floor_ok(facts.bill_cents, d):
        v.append(Violation("P6", "The discount would reduce the monthly bill below $40."))

    consent_problem = _consent_problem(consent) if require_consent else None
    if consent_problem:
        v.append(Violation("P7", consent_problem))

    if not facts.identity_verified and (d or months or credit):
        v.append(Violation("P8", "The customer's identity is not verified."))

    return Decision(not v, v, limits(facts, version))


def _commitment_problem(d: int, months: int, version: str) -> str | None:
    """P3: what's wrong with the commitment for this discount, or None."""
    if d == 0:
        allowed, reason = (0,), "A commitment is only taken with a discount: it must be 0 months."
    elif version == "relaxed-contract" and d <= 15:  # P3 as changed: only over 15% needs one
        allowed, reason = (0, COMMITMENT_MONTHS), "A commitment, if any, is 12 months."
    else:
        allowed, reason = (COMMITMENT_MONTHS,), "A discount requires a 12-month commitment."
    return None if months in allowed else reason


def _consent_problem(consent: Consent | None) -> str | None:
    """P7: the first problem with the consent, in the order policies.yaml lists them, or None."""
    if consent is None:
        return "No consent was recorded for this offer."
    if not consent.matches_offer:
        return "The consent is for a different offer."
    if consent.status != "approved":
        return f"The customer's consent is {consent.status}, not approved."
    if consent.used:
        return "That consent has already been used."
    return None
