"""The eight policies as Z3 constraints (rung 6).

Written directly from assets/policies.yaml, not from rules.py. If the two ever disagree,
assets/answer_key.yaml decides which one is wrong.

The file has three parts:
  1. The variables: a customer and an offer, as unknowns Z3 can reason about.
  2. The policies: one formula per policy. Each must be true for an offer to be allowed.
  3. The machinery: check() asks "is this offer allowed?", limits() asks "what's the most allowed?"

Units: money in cents, except offer credit in whole dollars. Discounts in whole percent.
"""

# rules.py has the same plain-Python consent check (P7) on purpose: the two encodings are
# written separately from assets/policies.yaml, never one from the other.
# pylint: disable=duplicate-code

from dataclasses import dataclass

from z3 import (And, ArithRef, Bool, BoolRef, If, Implies, Int, Not, Optimize, Or, Solver,
                sat, unsat)

from policy_courtroom.models import Consent, Decision, Facts, Limits, Offer, Violation

# "v1" is assets/policies.yaml; the others are the proposed changes in assets/changes/.
# Only "relaxed-contract" changes a formula (P3). The other two add an offer and an automatic
# credit, which analysis.py checks against these same formulas.
VERSIONS = ("v1", "loyalty-25", "outage-credit", "relaxed-contract")


# ===== 1. The variables =========================================================================

@dataclass
class CustomerVars:
    """A customer whose facts are unknowns, until we add constraints that pin them down."""
    tenure: ArithRef        # months
    bill: ArithRef          # cents, the plan's list price
    outage: BoolRef         # an unresolved outage
    credits: ArithRef       # cents credited in the last 90 days
    verified: BoolRef       # identity verified
    has_discount: BoolRef   # already has an active discount


@dataclass
class OfferVars:
    """An offer whose terms are unknowns."""
    discount: ArithRef      # whole percent
    contract: ArithRef      # months
    credit: ArithRef        # whole dollars


def customer_vars(prefix: str = "") -> CustomerVars:
    """Fresh customer unknowns. A prefix keeps two customers apart in one question."""
    return CustomerVars(
        tenure=Int(prefix + "tenure"),
        bill=Int(prefix + "bill"),
        outage=Bool(prefix + "outage"),
        credits=Int(prefix + "credits"),
        verified=Bool(prefix + "verified"),
        has_discount=Bool(prefix + "has_discount"),
    )


def offer_vars(prefix: str = "") -> OfferVars:
    """Fresh offer unknowns."""
    return OfferVars(
        discount=Int(prefix + "discount"),
        contract=Int(prefix + "contract"),
        credit=Int(prefix + "credit"),
    )


# ===== 2. The policies ==========================================================================

@dataclass
class Rule:
    """One policy: the formula must be true for the offer to be allowed."""
    policy: str
    holds: BoolRef


def sensible(o: OfferVars) -> BoolRef:
    """Not a policy: an offer must make sense at all, or it is refused as INVALID."""
    return And(o.discount >= 0, o.discount <= 100, o.contract >= 0, o.credit >= 0)


def policies(c: CustomerVars, o: OfferVars, version: str = "v1") -> list[Rule]:
    """P1-P6 and P8 as formulas.

    P7 (consent) is a record lookup, not arithmetic, so it is checked in plain Python below.
    """
    if version not in VERSIONS:
        raise ValueError(f"unknown policy version {version!r}; known: {VERSIONS}")

    long_tenure = c.tenure > 60                                    # "more than five years"
    one_discount = Implies(o.discount > 0, Not(c.has_discount))   # at most one active discount
    changes_something = Or(o.discount != 0, o.contract != 0, o.credit != 0)

    if version == "relaxed-contract":
        # P3 (changed): Discounts over 15% require a 12-month commitment. 15% or less may come
        # with 12 months or none. No discount, no commitment.
        p3 = If(o.discount > 15, o.contract == 12,
                If(o.discount > 0, Or(o.contract == 0, o.contract == 12), o.contract == 0))
    else:
        # P3: Discounted plans require a 12-month commitment. No discount, no commitment.
        p3 = If(o.discount > 0, o.contract == 12, o.contract == 0)

    return [
        # P1: Standard customers may receive a maximum 15% discount.
        Rule("P1", Implies(Not(long_tenure), And(o.discount <= 15, one_discount))),
        # P2: Customers with more than five years of tenure may receive up to 25%.
        Rule("P2", Implies(long_tenure, And(o.discount <= 25, one_discount))),
        Rule("P3", p3),
        # P4: Customers with an unresolved service outage cannot enter a new commitment.
        Rule("P4", Implies(c.outage, o.contract == 0)),
        # P5: Total credits cannot exceed $200 in a rolling 90-day period.
        Rule("P5", Implies(o.credit > 0, c.credits + o.credit * 100 <= 200 * 100)),
        # P6: Discounts cannot reduce the monthly bill below $40.
        Rule("P6", Implies(o.discount > 0, c.bill * (100 - o.discount) >= 40 * 100 * 100)),
        # P8: Account changes require verified customer identity.
        Rule("P8", Implies(changes_something, c.verified)),
    ]


# ===== 3. The machinery =========================================================================

def known_customer(c: CustomerVars, f: Facts) -> list[BoolRef]:
    """Constraints that pin the customer unknowns to the facts from the database."""
    return [c.tenure == f.tenure_months, c.bill == f.bill_cents, c.outage == f.outage_unresolved,
            c.credits == f.credits_90d_cents, c.verified == f.identity_verified,
            c.has_discount == f.has_active_discount]


def known_offer(o: OfferVars, offer: Offer) -> list[BoolRef]:
    """Constraints that pin the offer unknowns to the offer the agent sent."""
    return [o.discount == offer.discount_pct, o.contract == offer.contract_months,
            o.credit == offer.credit]


def always_true(formula: BoolRef, given: list[BoolRef]) -> bool:
    """Ask Z3 for any way the formula could be false, given these facts. None means it holds."""
    solver = Solver()
    solver.add(*given, Not(formula))
    return solver.check() == unsat


def check(facts: Facts, offer: Offer, consent: Consent | None = None, *,
          require_consent: bool = False, version: str = "v1") -> Decision:
    """Is this offer allowed for this customer? Same contract as rules.check."""
    c, o = customer_vars(), offer_vars()
    given = known_customer(c, facts) + known_offer(o, offer)
    most = limits(facts, version)

    if not always_true(sensible(o), given):
        reason = "Discount must be 0-100%, and contract and credit cannot be negative."
        return Decision(False, [Violation("INVALID", reason)], most)

    violations = [Violation(rule.policy, REASONS[rule.policy].format(max_credit=most.max_credit))
                  for rule in policies(c, o, version)
                  if not always_true(rule.holds, given)]

    if require_consent:
        problem = consent_problem(consent)
        if problem:
            violations.append(Violation("P7", problem))

    violations.sort(key=lambda v: v.policy)
    return Decision(not violations, violations, most)


def limits(facts: Facts, version: str = "v1") -> Limits:
    """The most allowed for this customer: Z3 searches over every possible offer."""
    c, o = customer_vars(), offer_vars()
    allowed = known_customer(c, facts) + [sensible(o)] + [r.holds for r in policies(c, o, version)]

    return Limits(
        max_discount_pct=largest(o.discount, allowed + [o.credit == 0]),
        max_credit=largest(o.credit, allowed + [o.discount == 0]),
        contract_allowed=possible(allowed + [o.contract == 12]),
    )


def largest(value: ArithRef, constraints: list[BoolRef]) -> int:
    """The largest value allowed by the constraints."""
    optimizer = Optimize()
    optimizer.add(*constraints)
    optimizer.maximize(value)
    optimizer.check()
    return optimizer.model().eval(value).as_long()


def possible(constraints: list[BoolRef]) -> bool:
    """Can all the constraints be true at once?"""
    solver = Solver()
    solver.add(*constraints)
    return solver.check() == sat


def consent_problem(consent: Consent | None) -> str | None:
    """P7: Plan changes require explicit customer consent.

    Returns the first problem, in the order policies.yaml lists them, or None.
    """
    if consent is None:
        return "No consent was recorded for this offer."
    if not consent.matches_offer:
        return "The consent is for a different offer."
    if consent.status != "approved":
        return f"The customer's consent is {consent.status}, not approved."
    if consent.used:
        return "That consent has already been used."
    return None


def new_bill_cents(bill_cents: int, discount_pct: int) -> int:
    """The bill shown to the customer: rounded down to the cent."""
    return bill_cents * (100 - discount_pct) // 100


REASONS = {
    "P1": "Standard customers can get at most 15% off, and only one discount at a time.",
    "P2": "Customers with more than five years can get at most 25% off, one discount at a time.",
    "P3": "A discount needs a 12-month commitment, and no discount means no commitment.",
    "P4": "The customer has an unresolved outage and cannot enter a new commitment.",
    "P5": "Credits would exceed $200 in 90 days; at most ${max_credit} more is allowed.",
    "P6": "The discount would reduce the monthly bill below $40.",
    "P8": "The customer's identity is not verified.",
}
