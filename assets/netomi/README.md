# Netomi agent files

One folder per Netomi virtual agent. Each folder holds everything you paste into or upload to that agent, and nothing else. The notes at the top of each file say which part goes in which field.

| Folder | Agent | Where the policies are | Files | Tools from the MCP server |
|---|---|---|---|---|
| `rung1-agent/` | Rung 1 | In the instructions | `instructions.md` | `get_customer_context`, `request_consent`, `apply_retention_offer` |
| `rung2-agent/` | Rung 2 | In the knowledge source | `instructions.md`, `knowledge.pdf` (upload it; edit `knowledge.md` and re-render with `render_knowledge_pdf.py`) | the same three |
| `rung3-agent/` | Rung 3 | In the playbook's steps | `instructions.md`, `playbook.md` | the same three |
| `rung4-6-agent/` | Rungs 4, 5 and 6 (one agent) | Nowhere in the agent: the playbook asks `check_offer`, and from rung 5 the apply tool enforces them | `instructions.md`, `playbook.md` | all four, adding `check_offer` |

- Every agent needs the same external MCP server, named Peak Mobile. The notebook prints its configuration in Section 3.
- Only the rung 2 agent has a knowledge source. Attach none to the others, or they could find the policies there too.
- The four `instructions.md` files share the same Response Instruction and Adjust Response text. The rung 3 and rung 4 to 6 copies are identical; rung 1 adds the policies, and rung 2 adds the knowledge tool section. `tests/test_netomi_assets.py` checks this, and that the policy text appears word for word only where each rung keeps it.
- Rungs 4, 5 and 6 differ only in the MCP server's policy mode (`open`, `rules`, `z3`), which the notebook sets. Nothing in this folder changes between them.
