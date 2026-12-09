# tests/test_ws.py - run with: python -m pytest -q
import uuid
from fastapi.testclient import TestClient
from server import db
from server.main import app

db.init_db()                       # make sure the tables exist


def make_user(prefix):
    """Create a throw-away user whose token equals its username."""
    name = f"{prefix}_{uuid.uuid4().hex[:6]}"
    db.create_user(name, "x")
    db.save_token(name, name)
    return name


def cid():
    return uuid.uuid4().hex


def test_deliver_exactly_once():
    c = TestClient(app)
    alice, bob = make_user("alice"), make_user("bob")
    with c.websocket_connect(f"/ws?token={alice}") as a, \
         c.websocket_connect(f"/ws?token={bob}") as b:
        m1 = cid()
        a.send_json({"type": "chat", "client_msg_id": m1, "to": bob, "text": "hi"})
        assert a.receive_json()["type"] == "ack"
        got = b.receive_json()
        assert got["type"] == "message" and got["text"] == "hi"

        # same client_msg_id sent again: acked but NOT delivered again
        a.send_json({"type": "chat", "client_msg_id": m1, "to": bob, "text": "hi"})
        assert a.receive_json()["type"] == "ack"

        # sentinel: the next thing bob receives must be the new message, not a duplicate
        a.send_json({"type": "chat", "client_msg_id": cid(), "to": bob, "text": "second"})
        a.receive_json()
        assert b.receive_json()["text"] == "second"


def test_sync_after_offline():
    c = TestClient(app)
    alice, carol = make_user("alice"), make_user("carol")
    with c.websocket_connect(f"/ws?token={alice}") as a:
        a.send_json({"type": "chat", "client_msg_id": cid(), "to": carol, "text": "while away"})
        a.receive_json()
    with c.websocket_connect(f"/ws?token={carol}") as cc:
        cc.send_json({"type": "sync", "last_seen_id": 0})
        history = cc.receive_json()
        assert history["type"] == "history"
        assert any(m["text"] == "while away" and m["from"] == alice
                   for m in history["messages"])


def test_closed_socket_does_not_break_others():
    c = TestClient(app)
    alice, bob = make_user("alice"), make_user("bob")
    with c.websocket_connect(f"/ws?token={alice}") as a:
        with c.websocket_connect(f"/ws?token={bob}"):
            pass                                   # bob disconnects here
        a.send_json({"type": "chat", "client_msg_id": cid(), "to": bob, "text": "hello?"})
        assert a.receive_json()["type"] == "ack"   # alice's connection still works


def test_group_message_reaches_member():
    c = TestClient(app)
    alice, bob = make_user("alice"), make_user("bob")
    gid = db.create_group("testgroup", alice, [bob])
    with c.websocket_connect(f"/ws?token={alice}") as a, \
         c.websocket_connect(f"/ws?token={bob}") as b:
        a.send_json({"type": "chat", "client_msg_id": cid(), "to": gid,
                     "is_group": True, "text": "hello group"})
        assert a.receive_json()["type"] == "ack"
        got = b.receive_json()
        assert got["text"] == "hello group" and got["is_group"] is True