"""Local Postgres for the demo: start it, reset it, query it, print results."""

from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row
from testcontainers.community.postgres import PostgresContainer

SQL_DIR = Path(__file__).resolve().parents[2] / "assets" / "sql"
POLICY_MODES = ("open", "rules", "z3")


def start_postgres(image: str = "postgres:17") -> tuple[PostgresContainer, str]:
    """Start Postgres in Docker. Returns the container (stop it at cleanup) and a libpq DSN."""
    container = PostgresContainer(image, driver=None)
    container.start()
    return container, container.get_connection_url()


def reset(dsn: str) -> None:
    """Drop and recreate every table, then load the seed customers."""
    with psycopg.connect(dsn, autocommit=True) as conn:
        for name in ("schema.sql", "seed.sql"):
            conn.execute((SQL_DIR / name).read_text())


def query(dsn: str, sql: str, params: Any = None) -> list[dict[str, Any]]:
    """Run one statement in its own transaction. Returns rows as dicts ([] if none)."""
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        cur = conn.execute(sql, params)
        return cur.fetchall() if cur.description else []


def set_policy_mode(dsn: str, mode: str, rung: int | None = None) -> None:
    """Switch the server's policy mode. The server reads it on every call, so no restart."""
    if mode not in POLICY_MODES:
        raise ValueError(f"policy_mode must be one of {POLICY_MODES}, got {mode!r}")
    query(dsn, "UPDATE settings SET policy_mode = %s, rung = %s", (mode, rung))


def print_table(rows: list[dict[str, Any]]) -> None:
    """Print rows as an aligned plain-text table."""
    if not rows:
        print("(no rows)")
        return
    cols = list(rows[0])
    cells = [[("" if r[c] is None else str(r[c])) for c in cols] for r in rows]
    widths = [max(len(c), *(len(row[i]) for row in cells)) for i, c in enumerate(cols)]
    print("  ".join(c.ljust(w) for c, w in zip(cols, widths)))
    print("  ".join("-" * w for w in widths))
    for row in cells:
        print("  ".join(v.ljust(w) for v, w in zip(row, widths)))


def customers(dsn: str) -> list[dict[str, Any]]:
    """Every customer with the facts the policies use, in dollars: who the agents will talk to."""
    return query(dsn, """
        SELECT c.account_id, c.name, c.tenure_months, c.plan, c.bill_cents / 100 AS bill,
               EXISTS (SELECT 1 FROM outages o WHERE o.account_id = c.account_id
                       AND o.resolved_at IS NULL) AS outage,
               COALESCE((SELECT sum(amount_cents) FROM credits k WHERE k.account_id = c.account_id
                         AND k.created_at > now() - interval '90 days'), 0) / 100 AS credits_90_days,
               c.identity_verified
        FROM customers c ORDER BY c.account_id""")
