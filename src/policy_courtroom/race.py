"""The race (Section 10): two sessions give Avery Shah a $50 credit at the same moment.

Avery already has $150 of credits in the last 90 days, so P5 ($200) allows only one more $50.
Direct tool calls, no agent, so it happens the same way every time. Each tool call opens its
own database connection on the server, like two agents working at once.

  open   both sessions call check_offer first (both see $150 and are told yes), then both apply.
  rules  both apply at once. The second waits for the first's lock, then sees $200: refused.
  z3     the same as rules, with the Z3 checks.
"""

import asyncio

from policy_courtroom import consent, db
from policy_courtroom.mcp_client import call_tool, local_url

AVERY = "PM-1009"
CREDIT = 50


async def race(dsn: str, mode: str) -> dict:
    """Run the race once in this policy mode, from a fresh database. Returns what happened."""
    db.reset(dsn)
    db.set_policy_mode(dsn, mode)
    url = local_url()
    offer = {"account_id": AVERY, "discount_pct": 0, "contract_months": 0, "credit": CREDIT}

    # Each session gets the customer's approval for its own $50 credit.
    consents = [await call_tool(url, "request_consent", **offer) for _ in range(2)]
    consent.answer_pending(dsn, AVERY, "approve")

    checks = []
    if mode == "open":  # rung 4 style: check first, then apply
        checks = [(await call_tool(url, "check_offer", **offer))["allowed"] for _ in range(2)]

    # Both sessions apply at the same moment.
    results = await asyncio.gather(*(
        call_tool(url, "apply_retention_offer", **offer, consent_id=c["consent_id"],
                  idempotency_key=f"race-{mode}-{session}")
        for session, c in enumerate(consents, start=1)))

    total = db.query(dsn, """
        SELECT sum(amount_cents) / 100 AS total FROM credits
        WHERE account_id = %s AND created_at > now() - interval '90 days'""", (AVERY,))[0]["total"]
    return {
        "policy_mode": mode,
        "check_offer said": " / ".join("yes" if c else "no" for c in checks) or "(not called)",
        "applied": " / ".join("yes" if r["applied"] else "refused" for r in results),
        "credits in 90 days": f"${total}",
        "P5 kept": total <= 200,
    }


async def run(dsn: str) -> list[dict]:
    """The race in all three modes."""
    return [await race(dsn, mode) for mode in ("open", "rules", "z3")]
