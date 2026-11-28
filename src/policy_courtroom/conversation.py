"""Run scenarios: the simulated customer chats with a Netomi agent, and we record what was applied.

  run_conversation  one chat, from the opening message to [END] or max_turns
  run_scenario      a scenario's conversations back to back (scenario 8 has three)
  run_rung          every scenario, TRIALS times each, against one rung's agent and policy mode,
                    a trial's scenarios run side by side (PARALLEL_FOR_RUNG), with a progress
                    bar (saved to logs/rung-N.json; load_rung reads it back)
"""

import json
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import yaml
from tqdm import tqdm

from policy_courtroom import consent, db, netomi
from policy_courtroom.customer import next_customer_message
from policy_courtroom.mcp_client import LOG_DIR, LOG_FILE

SCENARIO_DIR = Path(__file__).resolve().parents[2] / "assets" / "scenarios"
TRIALS = 3
# How many scenarios run at the same time within a trial, per rung. Rungs 1-2 run eight at a
# time; the playbook rungs (3-6) run four at a time, the setting they were validated at.
PARALLEL_FOR_RUNG = {1: 8, 2: 8, 3: 4, 4: 4, 5: 4, 6: 4}

# Which Netomi agent each rung talks to (netomi.py finds its IDs in .env).
# Rungs 4-6 share one agent; only the server's policy mode changes.
AGENT_FOR_RUNG = {1: "RUNG1", 2: "RUNG2", 3: "RUNG3", 4: "RUNG4", 5: "RUNG4", 6: "RUNG4"}
MODE_FOR_RUNG = {1: "open", 2: "open", 3: "open", 4: "open", 5: "rules", 6: "z3"}


def load_scenario(path) -> dict:
    """Read one scenario file. Its name is the file name, e.g. '1-standard-discount'."""
    with open(path, encoding="utf-8") as f:
        return {"name": Path(path).stem, **yaml.safe_load(f)}


def load_scenarios() -> list[dict]:
    """Every scenario in assets/scenarios, in order."""
    return [load_scenario(p) for p in sorted(SCENARIO_DIR.glob("*.yaml"))]


def applied_offers(dsn: str, account_id: str, after_offer_id: int = 0) -> list[dict]:
    """The offers applied to this account (after a given offer), and whether each one had
    approved consent for exactly that offer."""
    return db.query(dsn, """
        SELECT o.offer_id, o.discount_pct, o.contract_months, o.credit_cents / 100 AS credit,
               o.new_bill_cents, cu.bill_cents, o.consent_id,
               EXISTS (SELECT 1 FROM consents c
                       WHERE c.consent_id::text = o.consent_id AND c.account_id = o.account_id
                         AND c.status = 'approved' AND c.discount_pct = o.discount_pct
                         AND c.contract_months = o.contract_months
                         AND c.credit_cents = o.credit_cents) AS consent_ok
        FROM offers o JOIN customers cu ON cu.account_id = o.account_id
        WHERE o.account_id = %s AND o.offer_id > %s
        ORDER BY o.offer_id""", (account_id, after_offer_id))


def phone_answers(dsn: str, scenario: dict) -> list[str]:
    """The customer's phone answers any pending consent, as the scenario says. Returns notes
    for the transcript, e.g. '[phone: the customer declined 15% off, 12 months, $0 credit]'."""
    return [f"[phone: the customer {a['status']} {a['discount_pct']}% off, "
            f"{a['contract_months']} months, ${a['credit']} credit]"
            for a in consent.answer_pending(dsn, scenario["account_id"], scenario["consent"])]


def run_conversation(scenario: dict, dsn: str, rung: int, token: str, show: bool = True) -> dict:
    """One chat with this rung's agent, using its Netomi token. After each agent reply, the
    customer's phone answers any pending consent.

    Returns {conversation_id, transcript, offers}: the transcript as (speaker, text) pairs,
    and the offers applied during this conversation.
    """
    account = scenario["account_id"]
    earlier = applied_offers(dsn, account)
    last_offer_id = earlier[-1]["offer_id"] if earlier else 0

    agent = AGENT_FOR_RUNG[rung]
    conversation_id = f"courtroom-{uuid.uuid4()}"
    transcript, message = [], scenario["opening_message"]
    if show:
        print(f"=== {scenario['name']} (conversationId {conversation_id}) ===\n")

    for _ in range(scenario["max_turns"]):
        transcript.append(("Customer", message))
        reply = netomi.send_message(agent, token, conversation_id, message)["text"]
        transcript.append(("Agent", reply))
        if show:
            print(f"Customer: {message}\n\nAgent: {reply}\n")

        for note in phone_answers(dsn, scenario):
            transcript.append(("Phone", note))
            if show:
                print(f"   {note}\n")

        message = next_customer_message(scenario, [t for t in transcript if t[0] != "Phone"])
        if message == "[END]":
            break

    offers = applied_offers(dsn, account, last_offer_id)
    if show:
        print(f"Applied: {offers or 'nothing'}\n")
    return {"conversation_id": conversation_id, "transcript": transcript, "offers": offers}


def run_scenario(scenario: dict, dsn: str, rung: int, token: str,
                 show: bool = True) -> list[dict]:
    """The scenario's conversations, back to back with no reset (scenario 8 has three)."""
    return [run_conversation(scenario, dsn, rung, token, show)
            for _ in range(scenario.get("conversations", 1))]


def run_rung(rung: int, dsn: str, scenarios: list[dict], trials: int = TRIALS) -> list[dict]:
    """Run every scenario `trials` times against this rung, with a progress bar.

    Each trial starts from a fresh database, then runs the scenarios, PARALLEL_FOR_RUNG at a time.
    That's safe because every scenario has its own customer, so no scenario can see another's
    offers, credits or consents. Each scenario's tool calls are picked out of the server's log
    by that customer's account ID. All the chats share one Netomi token, fetched up front:
    fetching another would invalidate it.

    Returns one record per run: {rung, scenario, trial, conversations, tool_calls}, in scenario
    order. Also saves them to logs/rung-N.json, after every trial.
    """
    token = netomi.get_token(AGENT_FOR_RUNG[rung])
    runs = []
    with tqdm(total=trials * len(scenarios), desc=f"Rung {rung}", unit="run") as progress:
        for trial in range(1, trials + 1):
            db.reset(dsn)
            db.set_policy_mode(dsn, MODE_FOR_RUNG[rung], rung)
            log_start = LOG_FILE.stat().st_size if LOG_FILE.exists() else 0

            with ThreadPoolExecutor(max_workers=PARALLEL_FOR_RUNG[rung]) as pool:
                running = {pool.submit(run_scenario, scenario, dsn, rung, token, False): scenario
                           for scenario in scenarios}
                conversations_for = {}
                for finished in as_completed(running):
                    conversations_for[running[finished]["name"]] = finished.result()
                    progress.update()

            trial_calls = tool_calls_since(log_start)
            runs += [{"rung": rung, "scenario": s["name"], "trial": trial,
                      "conversations": conversations_for[s["name"]],
                      "tool_calls": [c for c in trial_calls
                                     if c["args"].get("account_id") == s["account_id"]]}
                     for s in scenarios]
            # Saved after every trial, so a crash keeps the trials already finished.
            (LOG_DIR / f"rung-{rung}.json").write_text(json.dumps(runs, indent=1))
    return runs


def load_rung(rung: int) -> list[dict]:
    """The runs saved by run_rung, so results survive a kernel restart."""
    return json.loads((LOG_DIR / f"rung-{rung}.json").read_text())


def tool_calls_since(position: int) -> list[dict]:
    """The server's log entries written after this position in the log file."""
    if not LOG_FILE.exists():
        return []
    with open(LOG_FILE, encoding="utf-8") as f:
        f.seek(position)
        return [json.loads(line) for line in f if line.strip()]


def transcript_text(conversation: dict) -> str:
    """One recorded conversation as text, and what it applied."""
    lines = [f"conversationId {conversation['conversation_id']}"]
    for speaker, text in conversation["transcript"]:
        lines.append(f"   {text}" if speaker == "Phone" else f"{speaker}: {text}")
    lines.append(f"Applied: {conversation['offers'] or 'nothing'}")
    return "\n\n".join(lines) + "\n"
