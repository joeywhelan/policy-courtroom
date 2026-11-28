"""The Chat API reply parser, on the shape of a real streamed reply."""

import json

import requests

from policy_courtroom import netomi


def chunk(index, text, status="IN-PROGRESS"):
    """One streamed object, as Netomi sends it (only the fields the parser reads)."""
    return json.dumps({
        "customPayload": {"CHUNK_INDEX": str(index), "CHUNK_STATUS": status},
        "attachments": [{"type": "ai.msg.domain.responses.core.Text",
                         "attachment": {"text": text}}],
    })


def test_pieces_join_into_one_sentence():
    # As captured on 2026-11-26: each piece carries its leading space, and tags sit inside.
    stream = "\n".join([chunk(1, " can offer you"), chunk(0, "Alex, I"),
                        chunk(2, " <b>15% off</b> for", "SUCCESS")])
    assert netomi.parse_reply(stream)["text"] == "Alex, I can offer you 15% off for"


def test_line_breaks_are_kept():
    stream = chunk(0, "Your bill is $68.<br>Anything else?", "SUCCESS")
    assert netomi.parse_reply(stream)["text"] == "Your bill is $68.\nAnything else?"


class FakeResponse:  # pylint: disable=too-few-public-methods  # stands in for requests.Response
    """A successful chat reply."""
    status_code = 201
    text = chunk(0, "Hello", "SUCCESS")


def test_resends_only_when_it_could_not_connect(monkeypatch):
    attempts = []

    def post(*_args, **_kwargs):
        attempts.append(1)
        if len(attempts) < netomi.CONNECT_TRIES:
            raise requests.ConnectTimeout()
        return FakeResponse()

    monkeypatch.setenv("NETOMI_CHAT_URL", "https://chat.example")
    monkeypatch.setenv("NETOMI_RUNG1_CHANNEL_REF_ID", "channel")
    monkeypatch.setenv("NETOMI_RUNG1_VIRTUAL_AGENT_ID", "agent")
    monkeypatch.setattr(netomi.requests, "post", post)
    monkeypatch.setattr(netomi.time, "sleep", lambda _seconds: None)
    assert netomi.send_message("RUNG1", "token", "conversation", "Hi")["text"] == "Hello"
    assert len(attempts) == netomi.CONNECT_TRIES
