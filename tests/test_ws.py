# tests/test_ws.py - run with: python -m pytest -q
from fastapi.testclient import TestClient
from server.main import app


def test_deliver_exactly_once():
    c = TestClient(app)
    with c.websocket_connect("/ws?token=alice1") as a, \
         c.websocket_connect("/ws?token=bob1") as b:
        a.send_json({"type": "chat", "client_msg_id": "m1", "to": "bob1", "text": "hi"})
        assert a.receive_json()["type"] == "ack"
        got = b.receive_json()
        assert got["type"] == "message" and got["text"] == "hi"

        # same client_msg_id sent again: acked but NOT delivered again
        a.send_json({"type": "chat", "client_msg_id": "m1", "to": "bob1", "text": "hi"})
        assert a.receive_json()["type"] == "ack"

        # sentinel: the next thing bob receives must be the new message, not a duplicate
        a.send_json({"type": "chat", "client_msg_id": "m2", "to": "bob1", "text": "second"})
        a.receive_json()
        assert b.receive_json()["text"] == "second"


def test_sync_after_offline():
    c = TestClient(app)
    with c.websocket_connect("/ws?token=alice2") as a:
        a.send_json({"type": "chat", "client_msg_id": "x1", "to": "carol2", "text": "while away"})
        a.receive_json()
    with c.websocket_connect("/ws?token=carol2") as cc:
        cc.send_json({"type": "sync", "last_seen_id": 0})
        history = cc.receive_json()
        assert history["type"] == "history"
        assert any(m["text"] == "while away" for m in history["messages"])


def test_closed_socket_does_not_break_others():
    c = TestClient(app)
    with c.websocket_connect("/ws?token=alice3") as a:
        with c.websocket_connect("/ws?token=bob3"):
            pass                                   # bob disconnects here
        a.send_json({"type": "chat", "client_msg_id": "y1", "to": "bob3", "text": "hello?"})
        assert a.receive_json()["type"] == "ack"   # alice's connection still works