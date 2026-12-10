"""
test_encapsulation.py - messages must arrive exactly as typed, on both protocols (Person D).

Mirrors the TA's check: Arabic text, quotes, braces, pipe, backslash, a literal \\n and \\t typed as
characters, several lines, and a few messages sent quickly in a row (none merged or split).
Both protocols carry each message as one JSON object, so JSON escaping handles every character.

Run from the repo root:   python -m pytest tests/test_encapsulation.py -v
"""
import uuid

import pytest
from fastapi.testclient import TestClient

from server import db
from server.main import app

# Everything that tends to break a hand-made format: Arabic, an emoji, both quote types, braces that
# look like our own JSON, a pipe, a real backslash, the two-character sequences \n and \t typed by the
# user (backslash + letter), real line breaks and a real tab, and spaces at both ends (never trimmed).
TRICKY = ('  مرحبا يا "صديقي" \'hi\' 👋\n'
          '{"type": "chat", "to": "x"} | pipe | back\\slash\n'
          'typed: \\n and \\t (not real ones)\n'
          '\treal tab, end\t ')


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    """Point db.py at a brand-new temp file for every test."""
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "test.db"))
    db.init_db()


@pytest.fixture
def client():
    return TestClient(app)


def make_user(prefix):
    """Create a user whose login token is simply its name (skips bcrypt, so tests stay fast).
    The random suffix keeps names unique across tests: the online-users list lives in memory,
    so a socket left over from a failed test can never receive another test's messages."""
    name = f"{prefix}_{uuid.uuid4().hex[:6]}"
    db.create_user(name, "x")
    db.save_token(name, name)
    return name


def http_send(client, sender, to, text):
    body = {"client_msg_id": uuid.uuid4().hex, "to": to, "text": text}
    return client.post("/api/send", json=body, headers={"Authorization": "Bearer " + sender})


def http_poll(client, user):
    return client.get("/api/poll?since=0", headers={"Authorization": "Bearer " + user}).json()["messages"]


def ws_chat(text, to):
    return {"type": "chat", "client_msg_id": uuid.uuid4().hex, "to": to, "text": text}


def test_tricky_text_websocket_to_websocket(client):
    alice, bob = make_user("alice"), make_user("bob")
    with client.websocket_connect(f"/ws?token={alice}") as a, \
         client.websocket_connect(f"/ws?token={bob}") as b:
        a.send_json(ws_chat(TRICKY, bob))
        assert a.receive_json()["type"] == "ack"
        assert b.receive_json()["text"] == TRICKY


def test_tricky_text_http_to_http(client):
    alice, bob = make_user("alice"), make_user("bob")
    assert http_send(client, alice, bob, TRICKY).status_code == 200
    assert [m["text"] for m in http_poll(client, bob)] == [TRICKY]


def test_tricky_text_across_protocols(client):
    """HTTP -> WebSocket and WebSocket -> HTTP keep the text identical too."""
    alice, bob = make_user("alice"), make_user("bob")
    with client.websocket_connect(f"/ws?token={bob}") as b:
        http_send(client, alice, bob, TRICKY)
        assert b.receive_json()["text"] == TRICKY            # pushed live over WebSocket
        b.send_json(ws_chat(TRICKY + " (reply)", alice))
        b.receive_json()                                       # ack
    assert http_poll(client, alice)[-1]["text"] == TRICKY + " (reply)"


def test_quick_burst_websocket_arrives_separate_and_in_order(client):
    alice, bob = make_user("alice"), make_user("bob")
    texts = [f"{i} {TRICKY}" for i in range(1, 21)]
    with client.websocket_connect(f"/ws?token={alice}") as a, \
         client.websocket_connect(f"/ws?token={bob}") as b:
        for t in texts:                                        # send all 20 without waiting
            a.send_json(ws_chat(t, bob))
        received = [b.receive_json()["text"] for _ in texts]
    assert received == texts                                   # 20 messages, none merged or split


def test_quick_burst_http_arrives_separate_and_in_order(client):
    alice, bob = make_user("alice"), make_user("bob")
    texts = [f"{i} {TRICKY}" for i in range(1, 21)]
    for t in texts:
        http_send(client, alice, bob, t)
    assert [m["text"] for m in http_poll(client, bob)] == texts
