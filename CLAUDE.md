# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Status

Complete. The notebook has run end to end against the four Netomi agents (configured by hand, Section 3), and that run's `logs/` are the final results. The user writes `assets/article.md`: edit it only when they ask. The title is "Reasoning in the Agent, Authority in the Tools" (no "Policy Courtroom" in it); the repo and package keep the name `policy-courtroom` / `policy_courtroom`. The design is in `assets/plan.md`; keep this file and the plan consistent when either changes. Section 1 empties `logs/`, so rerunning it replaces the final results.

## Commands

Python 3.14, managed with uv (`uv_build` backend, src layout).

```bash
uv sync                                        # install deps, including the dev group
uv run pytest                                  # all tests
uv run pytest tests/test_rules.py::test_name   # one test
uv run pytest tests/test_rules.py --policy-version relaxed-contract
                                               # the unedited rules tests against a proposed change
uv add <pkg>  /  uv add --dev <pkg>            # add a dependency (keeps uv.lock in sync)
uv run --with pylint pylint src/policy_courtroom tests   # lint (pylint isn't a project dependency)
POLICY_COURTROOM_DSN=postgresql://... uv run python -m policy_courtroom.mcp_server
                                               # MCP server alone (the notebook starts it via mcp_client.start_server)
```

Docker must be running: Postgres is started through testcontainers, not a local install. Every conversation (all six rungs) also needs the ngrok tunnel so Netomi can reach the MCP server, and `.env` (copy `.env.sample`) holds `MCP_PORT`, `MCP_AUTH_TOKEN` (the bearer token every MCP request must carry), `NGROK_DOMAIN` (a fixed domain, so Netomi's MCP config never changes), the Netomi Chat API credentials, each agent's channel reference ID / virtual agent ID (`NETOMI_RUNG{1,2,3,4}_*`; `netomi.py` takes which agent as an argument, and `conversation.AGENT_FOR_RUNG` maps rungs 4–6 to the one shared agent), and `ANTHROPIC_API_KEY` / `CUSTOMER_MODEL` for the simulated customer.

## What the project is

A demo notebook climbing a "ladder" of six ways to make a Netomi virtual agent follow eight business policies (P1–P8) for a fictional telecom's retention flow. The thesis is **reasoning in the agent, authority in the tools**. A Claude-simulated customer chats with the Netomi agent through the Chat API, the agent calls tools on our MCP server, and the notebook scores what actually landed in the `offers` table against `assets/answer_key.yaml`.

- Rungs 1–3 put the policies in the agent's instructions, its knowledge source, or its playbook (Netomi-side config in `assets/netomi/`, set up by hand in the console).
- Rungs 4–6 use one Netomi agent and change only the server's `policy_mode`.

## Architecture invariants

These cut across several modules and are easy to break:

- **`policy_mode` lives in the database** (`settings` table: `open` / `rules` / `z3`). The MCP server reads it on every call, so the server and the ngrok URL never restart between rungs. Don't make it a CLI flag or env var.
- **Only `check_offer` and `apply_retention_offer` depend on the mode.** `get_customer_context` and `request_consent` behave identically in every mode. In `open` mode, `apply_retention_offer` checks nothing (not policy, consent or identity). That is deliberate, because rungs 1–4 must be able to fail.
- **Enforced apply is one transaction:** lock the customer row, re-read facts, check all eight policies, check that the consent is approved, unused and matches the exact offer, then write the offer and any credit and mark the consent used, or write nothing. The row lock is what makes the race demo (`race.py`, Avery Shah) refuse the second $50 credit. A repeated `idempotency_key` returns the first result in every mode, but only applied offers are replayed: a refused attempt is checked again on retry. The Netomi agents use the `consent_id` as the idempotency key.
- **`rules.py` and `z3_policies.py` are written independently from the policy text**, never one derived from the other. A disagreement between them is a finding, and `answer_key.yaml` decides which is wrong. Both take a `version` (`v1` or one of the changes in `assets/changes/`).
- **Facts come from the database, never the conversation.** Identity (P8), tenure and outages are read from Postgres. Customers in scenarios lie on purpose.
- **Units:** tool arguments use whole-dollar credits and the database stores cents.
- **`assets/policies.yaml` (the policy text and its interpretations) is the single source of truth** for the answer key, `rules.py`, `z3_policies.py`, and the Netomi instructions and playbooks. The edge cases that matter: exactly 60 months is standard (P2 needs more than 60). A 0% discount must have no contract (0 months). Whole-percent discounts, at most one per customer, never stacking. P3 plus P4 together mean no discount during an outage. P5 counts credits only, over the trailing 90 days. P6 applies to the post-discount bill. Consent is confirmed out of band by `consent.py`.
- `answer_key.yaml` is written from the policies before the enforcing rungs exist. Don't tune it to match code output.
- `netomi.py` comes from the earlier `first-available` project (github.com/joeywhelan/first-available), changed to take which agent to talk to, to retry a message only when it couldn't connect (once connected it is never resent: the agent may already have acted), and to join a reply's streamed pieces before cleaning them.

## Conventions

- **Netomi files** (`assets/netomi/`, one folder per agent: `rung1-agent/`, `rung2-agent/`, `rung3-agent/`, `rung4-6-agent/`; its `README.md` has the map) follow the playbook rules from agent-ladder (github.com/joeywhelan/agent-ladder): `Step N - Name`, `Step N.M` branches, `Invoke` a tool written as the @ picker shows it (`PEAK_MOBILE/TOOL`), an exit on every branch, `→END PROCESS HERE` on every path, an Enforcement Summary, and no curly brackets or em dashes. Trace every kind of customer reply through every step before handing a playbook over. The knowledge source must be a PDF: after editing `rung2-agent/knowledge.md`, run `uv run --with markdown python assets/netomi/rung2-agent/render_knowledge_pdf.py`. Policy text there is copied word for word from `assets/policies.yaml`, and `tests/test_netomi_assets.py` checks it.

- **Netomi configuration stays realistic:** every agent keeps Netomi's default settings, including its recommended safeguards (Input Moderation's Negative sentiment and Repeated query loop). The user is a Netomi employee: narrative in the notebook, README and article says nothing negative about the product.

- **Images:** the prompts in `assets/prompts/` follow agent-ladder's format (exact permitted strings, exclusions, sizes for GitHub and LinkedIn). Every generated image goes through `assets/images/resize.sh` (`arch` preset for the README diagram, `1800x600` for section images, `--compress`), then is proofread against its prompt.

- **Simplicity and understandability override everything else.** The code is shown in the notebook and article. Prefer explicit, boring code over compact or clever code, and don't contort code to satisfy a linter. In the policy modules, write one check or formula per policy with the policy text as its comment.

- Notebook sections are a markdown cell holding only the heading `Section N - Title`, followed by one code cell. The explanations live in `assets/article.md`, not the notebook. The one exception is Section 3, whose markdown cell keeps the Netomi setup steps. Keep code cells short: display logic lives in the modules (`db.customers`, `results.report_rung`, `results.answer_key_table`, `analysis.print_review`).
- **Pylint is kept at 10.00/10** for `src/policy_courtroom`, `tests` and the notebook. The IDE lints the notebook as one module, so all imports live in its first cell; its one disable (`await-outside-async`, since Jupyter runs top-level `await`) is there too. Every disable carries a written reason next to it, as in `mcp_server.apply_retention_offer` (its six arguments are the tool's contract) and `z3_policies.py` (its P7 check duplicates `rules.py` on purpose). `pyproject.toml` exempts `test_*` functions from docstrings; helpers still need one.
- **Tests:** `tests/shared.py` holds what several test files use (the answer key, the seed customers' facts, the approved consent, the random-customer strategy); `tests/conftest.py` adds `--policy-version`, which sets `rules.VERSION` so the unedited tests run against a proposed change (Section 11 does this through `analysis.run_tests`).
- `reset` drops and reloads the schema and seed before each trial, so no trial sees another's offers. Within a trial `run_rung` runs the scenarios side by side (`PARALLEL_FOR_RUNG`: eight in rungs 1-2, four in the playbook rungs 3-6, the setting they were validated at); that's safe only because every scenario has its own customer, so keep it that way. `run_rung` fetches one Netomi token up front and passes it to every chat: fetching a new token invalidates the old one. Each run's tool calls are picked out of the log by account ID, and everything is recorded before the next reset. Scenario 8 runs three conversations back to back with no reset between them.
