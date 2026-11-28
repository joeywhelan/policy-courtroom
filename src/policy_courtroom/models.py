"""Data shared by rules.py and z3_policies.py: what goes in and what comes out.

No policy logic lives here, so sharing it doesn't break the independence of the two encodings.
Units: Facts are in cents (as stored). Offer.credit is whole dollars (as the tools receive it).
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Facts:
    """What the database says about the customer right now."""
    tenure_months: int
    bill_cents: int                 # list price; applying an offer never changes it
    outage_unresolved: bool
    credits_90d_cents: int
    identity_verified: bool
    has_active_discount: bool = False


@dataclass(frozen=True)
class Offer:
    """An offer as the tools receive it."""
    discount_pct: int
    contract_months: int
    credit: int                     # whole dollars


@dataclass(frozen=True)
class Consent:
    """The consent record the apply tool found for this offer (None if no record)."""
    status: str                     # pending / approved / declined
    used: bool
    matches_offer: bool             # same account and the exact same discount, contract and credit


@dataclass(frozen=True)
class Violation:
    """One broken policy (P1-P8, or INVALID), and why, in words the agent can pass on."""
    policy: str
    reason: str


@dataclass(frozen=True)
class Limits:
    """The most allowed: the most the customer could get right now, ignoring consent."""
    max_discount_pct: int
    max_credit: int                 # whole dollars
    contract_allowed: bool


@dataclass(frozen=True)
class Decision:
    """Whether an offer is allowed, every violation, and the most allowed instead."""
    allowed: bool
    violations: list[Violation] = field(default_factory=list)
    limits: Limits | None = None
