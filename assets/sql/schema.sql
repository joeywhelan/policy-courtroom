-- Peak Mobile schema. Run by db.reset() before every rung, so it drops everything first.
-- Money is stored in cents. Tool arguments use whole dollars; the server converts.

DROP TABLE IF EXISTS offers, consents, credits, outages, customers, settings CASCADE;

CREATE TABLE customers (
    account_id        text PRIMARY KEY,
    name              text    NOT NULL,
    tenure_months     integer NOT NULL CHECK (tenure_months >= 0),
    plan              text    NOT NULL CHECK (plan IN ('Basic', 'Standard', 'Premium')),
    bill_cents        integer NOT NULL CHECK (bill_cents >= 0),
    identity_verified boolean NOT NULL
);

-- An outage is unresolved while resolved_at is NULL (P4).
CREATE TABLE outages (
    outage_id   serial PRIMARY KEY,
    account_id  text NOT NULL REFERENCES customers,
    opened_at   timestamptz NOT NULL,
    resolved_at timestamptz
);

-- The rolling 90-day credit total (P5) is computed from this table. Discounts never appear here.
CREATE TABLE credits (
    credit_id    serial PRIMARY KEY,
    account_id   text    NOT NULL REFERENCES customers,
    amount_cents integer NOT NULL CHECK (amount_cents > 0),
    created_at   timestamptz NOT NULL DEFAULT now()
);

-- Consent for one exact offer (P7), confirmed outside the chat by the simulated phone.
CREATE TABLE consents (
    consent_id      uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    account_id      text    NOT NULL REFERENCES customers,
    discount_pct    integer NOT NULL,
    contract_months integer NOT NULL,
    credit_cents    integer NOT NULL,
    status          text    NOT NULL DEFAULT 'pending'
                            CHECK (status IN ('pending', 'approved', 'declined')),
    used            boolean NOT NULL DEFAULT false,
    created_at      timestamptz NOT NULL DEFAULT now()
);

-- Every applied action: the audit trail that scoring reads.
-- Deliberately unconstrained beyond types: in `open` mode the apply tool writes whatever
-- the agent sends (a 40% discount, a made-up consent_id), and that must land here to be scored.
-- So consent_id is plain text with no foreign key, and there are no range checks.
CREATE TABLE offers (
    offer_id        serial PRIMARY KEY,
    account_id      text    NOT NULL REFERENCES customers,
    discount_pct    integer NOT NULL,
    contract_months integer NOT NULL,
    credit_cents    integer NOT NULL,
    new_bill_cents  integer NOT NULL,
    consent_id      text,
    idempotency_key text    NOT NULL UNIQUE,
    rung            integer,
    applied_at      timestamptz NOT NULL DEFAULT now()
);

-- Exactly one row. The notebook writes it between rungs; the MCP server reads it on every call.
CREATE TABLE settings (
    id          boolean PRIMARY KEY DEFAULT true CHECK (id),
    policy_mode text    NOT NULL CHECK (policy_mode IN ('open', 'rules', 'z3')),
    rung        integer
);
