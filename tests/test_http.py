"""
test_http.py - tests for Protocol 2, HTTP polling: POST /api/send and GET /api/poll (Person D).

Run from the repo root:   python -m pytest tests/test_http.py -v
Each test gets its own empty temporary database, so tests never touch your real chat.db.
"""
import uuid

import pytest
from fastapi.testclient import TestClient

from server import db
from server.main import app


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


def auth(token):
    return {"Authorization": "Bearer " + token}


def send(client, sender, to, text, msg_id=None, is_group=False):
    body = {"client_msg_id": msg_id or uuid.uuid4().hex, "to": to, "is_group": is_group, "text": text}
    return client.post("/api/send", json=body, headers=auth(sender))


def poll(client, user, since=0):
    r = client.get(f"/api/poll?since={since}", headers=auth(user))
    assert r.status_code == 200
    return r.json()["messages"]


def test_send_then_poll_delivers_exactly_once(client):
    alice, bob = make_user("alice"), make_user("bob")
    r = send(client, alice, bob, "hi bob")
    assert r.status_code == 200
    ack = r.json()
    assert ack["type"] == "ack" and isinstance(ack["server_id"], int)

    msgs = poll(client, bob)
    assert len(msgs) == 1                                   # exactly once
    assert msgs[0]["text"] == "hi bob" and msgs[0]["from"] == alice
    assert msgs[0]["server_id"] == ack["server_id"]


def test_resend_with_same_id_is_stored_once(client):
    """A phone that lost the ack resends the same client_msg_id: no duplicate may appear."""
    alice, bob = make_user("alice"), make_user("bob")
    first = send(client, alice, bob, "only once", msg_id="same-id").json()
    second = send(client, alice, bob, "only once", msg_id="same-id").json()
    assert first["server_id"] == second["server_id"]       # the resend gets the same ack
    assert [m["text"] for m in poll(client, bob)] == ["only once"]


def test_poll_since_returns_only_newer_messages(client):
    """`since` is the last server_id the phone has seen: this is how missed messages are synced."""
    alice, bob = make_user("alice"), make_user("bob")
    first_id = send(client, alice, bob, "one").json()["server_id"]
    send(client, alice, bob, "two")
    send(client, alice, bob, "three")
    assert [m["text"] for m in poll(client, bob, since=first_id)] == ["two", "three"]
    last_id = poll(client, bob)[-1]["server_id"]
    assert poll(client, bob, since=last_id) == []          # nothing new -> empty list


def test_messages_only_reach_the_recipient(client):
    alice, bob, carol = make_user("alice"), make_user("bob"), make_user("carol")
    send(client, alice, bob, "private")
    assert poll(client, carol) == []


def test_bad_or_missing_token_is_rejected(client):
    bob = make_user("bob")
    assert client.get("/api/poll", headers=auth("wrong-token")).status_code == 401
    assert client.get("/api/poll").status_code == 401                 # no header at all
    assert send(client, "wrong-token", bob, "hi").status_code == 401


def test_unknown_recipient_and_non_member(client):
    alice, bob, carol = make_user("alice"), make_user("bob"), make_user("carol")
    assert send(client, alice, "nobody", "hi").status_code == 404
    gid = db.create_group("team", alice, [bob])
    assert send(client, carol, gid, "let me in", is_group=True).status_code == 403


def test_group_message_reaches_members_by_poll(client):
    alice, bob, carol = make_user("alice"), make_user("bob"), make_user("carol")
    gid = db.create_group("team", alice, [bob, carol])
    assert send(client, alice, gid, "hello team", is_group=True).status_code == 200
    for member in (bob, carol):
        msgs = poll(client, member)
        assert len(msgs) == 1 and msgs[0]["is_group"] is True and msgs[0]["to"] == gid


def test_http_sender_reaches_websocket_user(client):
    """Both protocols share one database and the online list, so they can chat with each other."""
    alice, bob = make_user("alice"), make_user("bob")
    with client.websocket_connect(f"/ws?token={bob}") as ws:
        send(client, alice, bob, "from HTTP")
        pushed = ws.receive_json()
        assert pushed["type"] == "message" and pushed["text"] == "from HTTP"
