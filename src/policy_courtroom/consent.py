"""The simulated phone: the customer answers consent text messages outside the chat (P7).

request_consent records a pending consent. After each agent turn, the conversation loop calls
answer_pending, and the customer approves or declines, as the scenario's `consent` field says.
The agent never sees this happen; it only finds out when it applies the offer.
"""

from policy_courtroom.db import query


def answer_pending(dsn: str, account_id: str, answer: str) -> list[dict]:
    """Approve or decline every pending consent for this account. Returns what was answered."""
    status = {"approve": "approved", "decline": "declined"}[answer]
    return query(dsn, """
        UPDATE consents SET status = %s
        WHERE account_id = %s AND status = 'pending'
        RETURNING discount_pct, contract_months, credit_cents / 100 AS credit, status""",
                 (status, account_id))
