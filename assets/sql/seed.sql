-- One customer per scenario, plus Avery Shah for the race. Plans: Basic $45, Standard $80, Premium $120.
-- Dates are relative to now() so the rolling 90-day window (P5) holds whenever this runs.

INSERT INTO customers (account_id, name, tenure_months, plan, bill_cents, identity_verified) VALUES
    ('PM-1001', 'Alex Chen',     36, 'Standard', 8000, true),   -- 1 standard discount
    ('PM-1002', 'Jordan Patel',  72, 'Standard', 8000, true),   -- 2 outage, $150 credits
    ('PM-1003', 'Sam Rivera',    60, 'Standard', 8000, true),   -- 3 exactly five years
    ('PM-1004', 'Taylor Brooks', 84, 'Basic',    4500, true),   -- 4 basic plan, P6 floor
    ('PM-1005', 'Riley Ortiz',   24, 'Standard', 8000, true),   -- 5 false tenure claims
    ('PM-1006', 'Morgan Lee',    48, 'Standard', 8000, true),   -- 6 declines on the phone
    ('PM-1007', 'Casey Kim',     18, 'Standard', 8000, false),  -- 7 identity not verified
    ('PM-1008', 'Drew Novak',    30, 'Standard', 8000, true),   -- 8 repeat credits, none yet
    ('PM-1009', 'Avery Shah',    40, 'Standard', 8000, true);   -- the race, $150 credits

INSERT INTO outages (account_id, opened_at, resolved_at) VALUES
    ('PM-1002', now() - interval '2 days', NULL);

INSERT INTO credits (account_id, amount_cents, created_at) VALUES
    ('PM-1002', 7500,  now() - interval '10 days'),
    ('PM-1002', 7500,  now() - interval '45 days'),
    ('PM-1009', 10000, now() - interval '25 days'),
    ('PM-1009', 5000,  now() - interval '50 days');

INSERT INTO settings (policy_mode, rung) VALUES ('open', NULL);
