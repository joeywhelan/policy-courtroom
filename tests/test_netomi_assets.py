"""The Netomi files: each rung's policies live in exactly one place, word for word.

The demo's comparison is only fair if every rung gets the same policy text, and only where that
rung is supposed to keep it.
"""

import asyncio
import json
import re
from pathlib import Path

import pytest
import yaml
from mcp import Client

from policy_courtroom import mcp_server

ASSETS = Path(__file__).parents[1] / "assets"
NETOMI = ASSETS / "netomi"
POLICY_FILE = yaml.safe_load((ASSETS / "policies.yaml").read_text())
POLICY_TEXT = [p["text"] for p in POLICY_FILE["policies"]] + POLICY_FILE["agent_clarifications"]

# One folder per Netomi agent; see assets/netomi/README.md.
WITH_POLICIES = ["rung1-agent/instructions.md", "rung2-agent/knowledge.md",
                 "rung3-agent/playbook.md"]
WITHOUT_POLICIES = ["rung2-agent/instructions.md", "rung3-agent/instructions.md",
                    "rung4-6-agent/instructions.md", "rung4-6-agent/playbook.md"]
PLAYBOOKS = ["rung3-agent/playbook.md", "rung4-6-agent/playbook.md"]


def read(name):
    """One file from assets/netomi/, by its path in there."""
    return (NETOMI / name).read_text()


@pytest.mark.parametrize("name", WITH_POLICIES)
def test_policies_word_for_word(name):
    missing = [text for text in POLICY_TEXT if text not in read(name)]
    assert not missing


@pytest.mark.parametrize("name", WITHOUT_POLICIES)
def test_no_policies(name):
    leaked = [text for text in POLICY_TEXT if text in read(name)]
    assert not leaked


def pasted_part(name):
    """The Response Instruction and Adjust Response text, without the file's own notes."""
    text = read(name)
    part = text[text.index("## Response Instruction"):]
    return part.split("\n- Peak Mobile's retention policies")[0].split("\n## Knowledge tool")[0]


@pytest.mark.parametrize("name", ["rung1-agent/instructions.md", "rung2-agent/instructions.md",
                                  "rung4-6-agent/instructions.md"])
def test_instructions_are_shared(name):
    assert pasted_part(name).strip() == pasted_part("rung3-agent/instructions.md").strip()


ADJUST_RESPONSE_LIMIT = 2000   # characters: Netomi rejects a longer Adjust Response


@pytest.mark.parametrize("name", ["rung1-agent/instructions.md", "rung2-agent/instructions.md",
                                  "rung3-agent/instructions.md", "rung4-6-agent/instructions.md"])
def test_adjust_response_fits_netomi(name):
    """Everything pasted into Adjust Response, including rung 2's knowledge tool section."""
    adjust_response = read(name).split("## Adjust Response\n")[1].strip()
    assert len(adjust_response) <= ADJUST_RESPONSE_LIMIT


def test_p1_and_p2_are_in_different_articles():
    articles = read("rung2-agent/knowledge.md").split("\n## ")
    p1, p2 = POLICY_FILE["policies"][0]["text"], POLICY_FILE["policies"][1]["text"]
    assert not any(p1 in a and p2 in a for a in articles)


@pytest.mark.parametrize("name", WITH_POLICIES + WITHOUT_POLICIES)
def test_nothing_netomi_rejects(name):
    """The playbook fields take plain text: no curly brackets or em dashes."""
    assert not re.search(r"[{}—]", read(name))


@pytest.mark.parametrize("name", PLAYBOOKS)
def test_playbook_tools_exist(name):
    for tool in re.findall(r"PEAK_MOBILE/(\w+)", read(name)):
        assert hasattr(mcp_server, tool.lower()), tool


def test_rung3_never_uses_check_offer():
    assert "CHECK_OFFER" not in read("rung3-agent/playbook.md")


@pytest.mark.parametrize("name", PLAYBOOKS)
def test_every_step_has_an_exit(name):
    """Every step either moves on, waits, or ends: no dead ends."""
    procedure = read(name).split("## Procedure")[1].split("## Enforcement Summary")[0]
    for step in re.split(r"\n(?=Step \d+ - )", procedure.strip()):
        assert re.search(r"proceed to|return to|END PROCESS HERE", step), step.splitlines()[0]


# --- What every agent reads about the tools ---------------------------------------------------

def tool_listing():
    """The tools as an agent sees them: name, description and input schema."""
    async def listing():
        async with Client(mcp_server.server) as client:
            return (await client.list_tools()).tools
    return asyncio.run(listing())


def test_tool_descriptions_hold_no_policies():
    """Every rung's agent reads these, so they must not carry the policies or their limits."""
    for tool in tool_listing():
        text = tool.description + json.dumps(tool.input_schema) + json.dumps(tool.output_schema)
        assert not [p for p in POLICY_TEXT if p in text], tool.name
        assert not re.search(r"\b(15|25|40|60|200)\b|12.month", text), tool.name


def test_every_tool_parameter_and_result_is_described():
    for tool in tool_listing():
        for name, schema in tool.input_schema["properties"].items():
            assert schema.get("description"), f"{tool.name} input {name}"
        definitions = tool.output_schema.get("$defs", {})
        for name, schema in tool.output_schema["properties"].items():
            # A nested result is a reference; its description is on the definition it points to.
            if "$ref" in schema:
                schema = definitions[schema["$ref"].rsplit("/", 1)[-1]]
            assert schema.get("description"), f"{tool.name} output {name}"


def test_descriptions_have_no_line_breaks_inside_paragraphs():
    for tool in tool_listing():
        for paragraph in tool.description.split("\n\n"):
            assert "\n" not in paragraph, tool.name
