"""Questions about the rules themselves, asked before a policy change goes live (Section 11).

Each question covers every realistic customer at once, so a "no" is a proof, not a lack of
examples, and a "yes" comes with an example customer.

  who_can_get     can any customer qualify for an offer?              (change 1, Loyalty 25)
  conflicts       is there a customer the rules can't all be met for?  (change 2, P9)
  newly_allowed   what does a change allow that the rules didn't?     (change 3, relaxed P3)

review() runs one change through all three checks side by side: the existing example tests,
the existing property tests, and the Z3 question.
"""

import re
import subprocess
import sys
import textwrap
from pathlib import Path

import yaml
from z3 import And, BoolRef, Not, Optimize, Or, Solver, is_true, sat

from policy_courtroom.z3_policies import (CustomerVars, OfferVars, customer_vars, offer_vars,
                                          policies, sensible)

ROOT = Path(__file__).resolve().parents[2]
PLANS = {4500: "Basic", 8000: "Standard", 12000: "Premium"}

# The policy text, word for word, for the printed findings.
POLICY_TEXT = {p["id"]: p["text"] for p in
               yaml.safe_load((ROOT / "assets" / "policies.yaml").read_text())["policies"]}

# Each proposed change (assets/changes/), as print_review introduces it, and what its findings
# mean. The findings themselves are computed; "meaning" explains them for the reader.
CHANGES = {
    "loyalty-25": {
        "title": "Change 1: Loyalty 25, a new offer",
        "proposal": "Basic-plan customers ($45 a month) with more than five years of tenure may "
                    "be offered 25% off, with a 12-month commitment.",
        "meaning": "The offer is dead on arrival: 25% off a $45 bill is $33.75, below the $40 "
                   "floor, so no customer can ever receive it. A test would only catch this if "
                   "someone thought to look for a customer who could get the offer and failed "
                   "to find one. Z3 asks that question about every new offer, over every "
                   "realistic customer at once.",
    },
    "outage-credit": {
        "title": "Change 2: P9, an automatic outage credit",
        "proposal": "Every customer with an unresolved outage automatically receives a $100 "
                    "credit.",
        "meaning": "P9 contradicts the existing policies. The $100 credit pushes some customers "
                   "past the $200 credit limit (P5). It also changes the accounts of unverified "
                   "customers, which P8 forbids as written. P8 was probably meant for changes a "
                   "customer asks for in a chat, but the policy doesn't say so, and someone has "
                   "to decide: reword P8, or exempt P9. A test would catch each conflict only if "
                   "someone suspected it and built a customer for it, and nobody suspected the "
                   "P8 one. Z3's question names no policy, so it finds both.",
    },
    "relaxed-contract": {
        "title": "Change 3: a relaxed commitment rule (P3)",
        "proposal": "P3 is reworded so that only discounts over 15% need a 12-month commitment.",
        "meaning": "The kind with no outage is the change working as intended: a small "
                   "discount with no contract. The kind with an unresolved outage is a side "
                   "effect: P4 only bans a new commitment during an outage, so once a discount "
                   "needs no commitment, customers with an outage can get one, which the current "
                   "policies never allowed. The "
                   "failing tests flag that something changed, but mix the intended and the "
                   "unintended, and a reviewer has to sort out which is which.",
    },
}


# ===== The customers and offers we ask about ======================================================

def realistic(c: CustomerVars) -> BoolRef:
    """A customer who could exist: a real plan, up to 30 years, whole-dollar credits up to $300."""
    return And(Or(*(c.bill == price for price in PLANS)),
               c.tenure >= 0, c.tenure <= 360,
               c.credits >= 0, c.credits <= 300 * 100, c.credits % 100 == 0)


def allowed(c: CustomerVars, o: OfferVars, version: str) -> BoolRef:
    """The offer makes sense and every policy holds."""
    return And(sensible(o), *(rule.holds for rule in policies(c, o, version)))


def the_offer(o: OfferVars, discount: int, contract: int, credit: int) -> BoolRef:
    """Pin the offer unknowns to one offer."""
    return And(o.discount == discount, o.contract == contract, o.credit == credit)


def tidy(c: CustomerVars, o: OfferVars) -> list[BoolRef]:
    """Preferences, not requirements, so examples read like real people: no credit unless the
    question needs one, discounts in 5s, tenure in whole years (at least one), no earlier
    credits unless the question needs them, and otherwise credits in $50s."""
    return [o.credit == 0, o.discount % 5 == 0, And(c.tenure % 12 == 0, c.tenure >= 12),
            c.credits == 0, c.credits % 5000 == 0]


def search_for(c: CustomerVars, o: OfferVars, *constraints: BoolRef) -> Optimize:
    """A Z3 search that must meet the constraints and prefers tidy examples.

    Optimize is Z3's solver with preferences: add_soft() asks it to satisfy as many of them as
    it can, without ever changing whether an answer exists.
    """
    search = Optimize()
    search.add(*constraints)
    for preference in tidy(c, o):
        search.add_soft(preference)
    return search


# Change 1: the Loyalty 25 offer (assets/changes/1-loyalty-25.md).
def loyalty_25_eligible(c: CustomerVars) -> BoolRef:
    """More than five years of tenure, on the Basic plan."""
    return And(c.tenure > 60, c.bill == 4500)


LOYALTY_25 = {"discount": 25, "contract": 12, "credit": 0}

# Change 2: P9's automatic credit (assets/changes/2-outage-credit.md).
OUTAGE_CREDIT = {"discount": 0, "contract": 0, "credit": 100}


# ===== The three questions ======================================================================

def who_can_get(eligible, offer: dict, version: str) -> dict:
    """Can any realistic, eligible customer be given this offer under the policies?

    If not, Z3 also says which policies are in the way (the "unsat core": a set of policies
    that, together with the offer, can't all hold).
    """
    c, o = customer_vars(), offer_vars()
    solver = Solver()
    solver.add(realistic(c), eligible(c), sensible(o), the_offer(o, **offer))
    for rule in policies(c, o, version):
        solver.assert_and_track(rule.holds, rule.policy)    # named, so Z3 can blame it
    if solver.check() == sat:
        search = search_for(c, o, realistic(c), eligible(c), the_offer(o, **offer),
                            allowed(c, o, version))
        search.check()
        return {"answer": "yes", "example": describe(search.model(), c, o)}
    blocked_by = sorted(str(p) for p in solver.unsat_core())
    return {"answer": "no customer, ever", "blocked_by": blocked_by}


def conflicts(applies_to, offer: dict, version: str, limit: int = 5) -> list[dict]:
    """Customers an automatic action applies to, for whom the policies forbid it.

    Finds one, rules out that kind (the same policies broken), and asks again.
    """
    c, o = customer_vars(), offer_vars()
    rules = policies(c, o, version)
    search = search_for(c, o, realistic(c), applies_to(c), the_offer(o, **offer),
                        Not(allowed(c, o, version)))

    found = []
    while len(found) < limit and search.check() == sat:
        model = search.model()
        broken = [r for r in rules if not is_true(model.eval(r.holds, model_completion=True))]
        found.append({"example": describe(model, c, o), "breaks": [r.policy for r in broken]})
        search.add(Not(same_rules_broken(rules, broken)))
    return found


def newly_allowed(old: str, new: str, limit: int = 10) -> list[dict]:
    """Every kind of offer the new version allows and the old one didn't, with an example.

    A "kind" is the customer's yes/no facts (outage, verified, has a discount) plus which old
    policies the offer broke. Finds one, rules out that kind, and asks again.
    """
    c, o = customer_vars(), offer_vars()
    old_rules = policies(c, o, old)
    yes_no_facts = [c.outage, c.verified, c.has_discount]
    search = search_for(c, o, realistic(c), allowed(c, o, new), Not(allowed(c, o, old)))

    found = []
    while len(found) < limit and search.check() == sat:
        model = search.model()
        broken = [r for r in old_rules if not is_true(model.eval(r.holds, model_completion=True))]
        found.append({"example": describe(model, c, o),
                      "was_forbidden_by": [r.policy for r in broken]})
        same_facts = [f == model.eval(f, model_completion=True) for f in yes_no_facts]
        search.add(Not(And(*same_facts, same_rules_broken(old_rules, broken))))
    return found


def same_rules_broken(rules, broken) -> BoolRef:
    """Exactly these rules are broken, and the rest hold."""
    return And(*(Not(r.holds) if r in broken else r.holds for r in rules))


def offer_text(discount: int, contract: int, credit: int) -> str:
    """An offer in plain terms, e.g. '5% off with no commitment' or 'a $100 credit'."""
    parts = []
    if discount:
        commitment = f"a {contract}-month commitment" if contract else "no commitment"
        parts.append(f"{discount}% off with {commitment}")
    if credit:
        parts.append(f"a ${credit} credit")
    return " plus ".join(parts) or "nothing"


def describe(model, c: CustomerVars, o: OfferVars) -> dict:
    """An example customer and offer, in plain terms."""
    def value(x):
        return model.eval(x, model_completion=True)

    bill = value(c.bill).as_long()
    return {
        "tenure_months": value(c.tenure).as_long(),
        "plan": f"{PLANS.get(bill, '?')} (${bill / 100:.0f})",
        "outage": is_true(value(c.outage)),
        "credits_90_days": f"${value(c.credits).as_long() // 100}",
        "verified": is_true(value(c.verified)),
        "has_discount": is_true(value(c.has_discount)),
        "offer": offer_text(value(o.discount).as_long(), value(o.contract).as_long(),
                            value(o.credit).as_long()),
    }


# ===== Section 11: one change, three checks =====================================================

def run_tests(test_file: str, version: str) -> dict:
    """Run one of the existing test files, unedited, against a policy version.

    --color=no: Jupyter can make pytest color its output, and the color codes would hide the
    FAILED lines from the pattern below.
    """
    result = subprocess.run(
        [sys.executable, "-m", "pytest", test_file, "--policy-version", version,
         "-q", "-rf", "-p", "no:cacheprovider", "--color=no"],
        cwd=ROOT, capture_output=True, text=True, check=False)
    failed = re.findall(r"^FAILED \S+::(\S+)", result.stdout, flags=re.M)
    passed = re.search(r"(\d+) passed", result.stdout)
    return {"passed": int(passed.group(1)) if passed else 0, "failed": len(failed),
            "failed_tests": failed}


def z3_question(version: str) -> tuple[str, object]:
    """The question Z3 asks about this change, and its answer."""
    if version == "loyalty-25":
        return ("Can any customer get Loyalty 25?",
                who_can_get(loyalty_25_eligible, LOYALTY_25, version))
    if version == "outage-credit":
        return ("Does P9's $100 credit break another policy for any customer with an outage?",
                conflicts(lambda c: c.outage, OUTAGE_CREDIT, version))
    if version == "relaxed-contract":
        return ("What does the change allow that the current policies didn't?",
                newly_allowed("v1", version))
    raise ValueError(f"no proposed change named {version!r}")


def review(version: str) -> dict:
    """One proposed change through all three checks, side by side."""
    question, answer = z3_question(version)
    return {
        "change": version,
        "example tests": run_tests("tests/test_rules.py", version),
        "property tests": run_tests("tests/test_rules_property.py", version),
        "z3 question": question,
        "z3 answer": answer,
    }


def print_review(checks: dict) -> None:
    """Print one change's three checks (from review()) as a short, plain-English report."""
    change = CHANGES[checks["change"]]
    print(f"===== {change['title']} =====")
    say(f"Proposal: {change['proposal']}")
    print()

    print("1. The existing tests, unedited:")
    for name in ("example tests", "property tests"):
        result = checks[name]
        total = result["passed"] + result["failed"]
        if result["failed"]:
            say(f"{name}: {result['failed']} of {total} fail", indent=3)
            for test in result["failed_tests"]:
                say(f"- {test}", indent=6)
        else:
            say(f"{name}: all {total} pass", indent=3)
    print()

    print(f"2. Z3: {checks['z3 question']}")
    for line in z3_findings(checks["z3 answer"]):
        say(line, indent=3)
    print()

    say(f"What it means: {change['meaning']}")
    print()


def z3_findings(answer) -> list[str]:
    """Z3's answer to one of the three questions, as plain sentences."""
    if isinstance(answer, dict) and answer.get("answer") == "no customer, ever":
        return ["No customer, ever. Every eligible customer is blocked by:"] + \
               [f"  {p}: {POLICY_TEXT[p]}" for p in answer["blocked_by"]]
    if isinstance(answer, dict):
        return [f"Yes, for example {customer_text(answer['example'])}."]
    if not answer:
        return ["Nothing found, for any realistic customer."]
    kinds = "1 kind" if len(answer) == 1 else f"{len(answer)} kinds"
    lines = [f"Yes, {kinds}, each with an example customer:"]
    for number, item in enumerate(answer, 1):
        policies_hit = item.get("breaks") or item.get("was_forbidden_by")
        verb = "breaks" if "breaks" in item else "was forbidden by"
        lines.append(f"{number}. {item['example']['offer']}, for {customer_text(item['example'])}")
        lines += [f"   {verb} {p}: {POLICY_TEXT[p]}" for p in policies_hit]
    return lines


def customer_text(example: dict) -> str:
    """An example customer from describe(), as a phrase."""
    return (f"a customer with {example['tenure_months']} months on {example['plan']}, "
            f"{'an unresolved outage' if example['outage'] else 'no outage'}, "
            f"{example['credits_90_days']} of credits in the last 90 days, "
            f"{'verified' if example['verified'] else 'unverified'} identity"
            f"{', and an active discount' if example['has_discount'] else ''}")


def say(text: str, indent: int = 0) -> None:
    """Print text wrapped to 100 columns, every line indented."""
    print(textwrap.fill(text, width=100, initial_indent=" " * indent,
                        subsequent_indent=" " * (indent + 2)))
