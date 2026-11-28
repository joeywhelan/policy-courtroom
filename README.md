# Reasoning in the Agent, Authority in the Tools
## Contents
1.  [Summary](#summary)
2.  [Presentation](#presentation)
3.  [Architecture](#architecture)
4.  [Features](#features)
5.  [Prerequisites](#prerequisites)
6.  [Installation](#installation)
7.  [Usage](#usage)
8.  [Tests](#tests)

## Summary <a name="summary"></a>
A notebook that climbs a ladder of six ways to make a Netomi Virtual Agent (VA) follow business policy, from the easiest to build to the strongest, and measures where each one breaks. The VA handles retention for Peak Mobile, a fictional telecom: customers who want a discount or a credit. Every rung uses the same eight policies; only where they live, and who enforces them, changes.

| Rung | Where the policies live | Who enforces them |
| --- | --- | --- |
| 1 | The agent's instructions | The agent |
| 2 | The knowledge source (searched) | The agent |
| 3 | The playbook's steps | The agent |
| 4 | A `check_offer` tool the agent may call | The agent (the apply tool trusts it) |
| 5 | Python rules inside the apply tool | The tool |
| 6 | Z3 constraints inside the apply tool | The tool, plus analysis before changes |

## Presentation <a name="presentation"></a>
[Slide deck](https://joeywhelan.github.io/policy-courtroom/)

## Architecture <a name="architecture"></a>
![architecture](assets/images/arch.png)

- Four Netomi VAs (rungs 1, 2, 3, and one shared by rungs 4–6) reside in Netomi's cloud and call the tools on a local MCP server, reached through an ngrok tunnel with a bearer token.
- The MCP server (`mcp_server.py`) has four tools: `get_customer_context`, `check_offer`, `request_consent` and `apply_retention_offer`. A policy mode stored in the database decides whether the apply tool enforces the policies, and with which code (`rules.py` or `z3_policies.py`). The server reads it on every call, so it never restarts between rungs.
- Postgres runs locally in Docker, through testcontainers. It holds the customers, outages, credits, consents and every applied offer.
- The harness (`conversation.py`) chats with one rung's VA at a time through the Netomi Chat API: eight scenarios at once in rungs 1–2, four at once in the playbook rungs 3–6. The customer is simulated by Claude (`customer.py`, through the Anthropic API), playing a persona from a scenario file. A simulated phone approves or declines each consent request outside the chat.
- `race.py` calls the apply tool directly, with no agent, to show two sessions crediting the same customer at once (Section 10).
- Every tool call is logged to `logs/`, and every conversation is scored against an answer key written by hand from the policies, never by the code under test.

## Features <a name="features"></a>
- Jupyter notebook, one section per rung
- Eight policies, their interpretations and the answer key in `assets/`, written before any enforcing code
- The same policies in two independent encodings, plain Python (`rules.py`) and Z3 (`z3_policies.py`), tested to agree on thousands of random customers
- Netomi files in `assets/netomi/`, one folder per agent: instructions, a Help Center knowledge source (PDF), and two Text playbooks (rung 3, and rungs 4–6) checked with Netomi's playbook validator
- Eight scenarios, each run three times per rung: pushy customers, an outage, the five-year boundary, the $40 floor, false claims, a declined consent, an unverified identity and repeated credits
- Measurements per rung: forbidden actions applied, money at risk, allowed offers wrongly blocked, and correct conversations
- The race: two sessions crediting the same customer at the same moment, with and without enforcement in the tool
- Policy changes: three proposed changes, each with a hidden problem (a dead offer, a contradiction, a side effect), run through the existing example tests, property-based tests (Hypothesis) and Z3 analysis, with a plain-English report of what each check found

## Prerequisites <a name="prerequisites"></a>
- Python 3.14 and uv
- Docker, running
- ngrok account with a static domain
- Anthropic API key (the simulated customer)
- Netomi account: four AI agents with Chat API access
- Google Chrome, only to re-render the knowledge source PDF after editing `assets/netomi/rung2-agent/knowledge.md`

## Installation <a name="installation"></a>
- Copy `.env.sample` to `.env` and fill in the values
- `uv sync`
- `ngrok config add-authtoken <your token>`

## Usage <a name="usage"></a>
- Execute notebook Section 1, then configure the four Netomi agents as described in Section 3, from the files in `assets/netomi/`. Keep Netomi's default agent settings
- Execute the remaining sections in order. A full run takes about 75 minutes: about 6 minutes each for rungs 1–2 and 15 for each playbook rung
- Each rung's runs are saved in `logs/` (gitignored) after every trial, with every tool call the server received. Section 1 empties `logs/` at the start of each run, so copy anything you want to keep before running it again
- Section 13 stops the MCP server, ngrok and Postgres; the logs stay

## Tests <a name="tests"></a>
- `uv run pytest`: the rules, the Z3 encoding and its agreement with the rules, scoring, and the Netomi files
- `uv run pytest tests/test_rules.py --policy-version relaxed-contract`: the existing rules tests, unedited, against a proposed policy change (as Section 11 does)
