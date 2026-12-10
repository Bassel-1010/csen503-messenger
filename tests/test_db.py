"""
test_db.py - tests for the database, accounts and group visibility (Person B).

Run from the repo root:   py -m pytest tests/test_db.py -v
Each test gets its own empty temporary database, so tests never affect
each other or your real chat.db.
"""
import os
import sqlite3
import sys

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

# Import through the `server` package, the same way main.py does. Importing plain `db`
# would load a second copy of the module, and the temp-database patch below would miss the real one.
from server import auth, db


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    """Point db.py at a brand-new temp file for every test."""
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "test.db"))
    db.init_db()


@pytest.fixture
def client():
    """A test client for the auth routes (no real server needed)."""
    app = FastAPI()
    app.include_router(auth.router)
    return TestClient(app)


def count_rows(table):
    conn = sqlite3.connect(db.DB_PATH)
    n = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    conn.close()
    return n


def make_users(*names):
    for n in names:
        db.create_user(n, "hash")


# ---------- duplicate protection ----------

def test_same_client_msg_id_saved_once():
    make_users("ali", "sara")
    id1, new1 = db.save_message("m1", "ali", "hi", recipient="sara")
    id2, new2 = db.save_message("m1", "ali", "hi", recipient="sara")
    assert new1 is True
    assert new2 is False            # second save detected as a duplicate
    assert id1 == id2               # original id returned, so ack still works
    assert count_rows("messages") == 1


def test_duplicate_username_rejected():
    assert db.create_user("ali", "h") is True
    assert db.create_user("ali", "h") is False


# ---------- accounts ----------

def test_register_and_login_ok(client):
    r = client.post("/register", json={"username": "ali", "password": "1234"})
    assert r.status_code == 200
    r = client.post("/login", json={"username": "ali", "password": "1234"})
    assert r.status_code == 200
    token = r.json()["token"]
    assert len(token) == 32
    assert db.get_username_by_token(token) == "ali"


def test_wrong_password_rejected(client):
    client.post("/register", json={"username": "ali", "password": "1234"})
    r = client.post("/login", json={"username": "ali", "password": "wrong"})
    assert r.status_code == 401


def test_unknown_user_rejected(client):
    r = client.post("/login", json={"username": "ghost", "password": "1234"})
    assert r.status_code == 401


def test_password_not_stored_in_plain_text(client):
    client.post("/register", json={"username": "ali", "password": "1234"})
    stored = db.get_user("ali")["password_hash"]
    assert stored != "1234"
    assert stored.startswith("$2")  # bcrypt hash prefix


def test_duplicate_registration_rejected(client):
    body = {"username": "ali", "password": "1234"}
    assert client.post("/register", json=body).status_code == 200
    assert client.post("/register", json=body).status_code == 409


# ---------- history and groups ----------

def test_history_returns_only_messages_after_last_id():
    make_users("ali", "sara")
    id1, _ = db.save_message("m1", "ali", "one", recipient="sara")
    id2, _ = db.save_message("m2", "ali", "two", recipient="sara")
    got = db.get_messages_since("sara", id1)
    assert [m["id"] for m in got] == [id2]


def test_group_message_reaches_members_only():
    make_users("ali", "sara", "omar", "dina")
    gid = db.create_group("team", "ali", ["sara", "omar"])
    db.save_message("g1", "ali", "hello team", group_id=gid)
    for member in ("ali", "sara", "omar"):
        assert len(db.get_messages_since(member, 0)) == 1
    assert db.get_messages_since("dina", 0) == []     # not a member


def test_group_messages_are_not_one_to_one_messages():
    make_users("ali", "sara", "omar")
    gid = db.create_group("team", "ali", ["sara", "omar"])
    db.save_message("g1", "ali", "to group", group_id=gid)
    db.save_message("d1", "ali", "to sara only", recipient="sara")

    sara = db.get_messages_since("sara", 0)
    group_msgs = [m for m in sara if m["group_id"] is not None]
    direct_msgs = [m for m in sara if m["group_id"] is None]
    assert len(group_msgs) == 1 and group_msgs[0]["recipient"] is None
    assert len(direct_msgs) == 1 and direct_msgs[0]["text"] == "to sara only"

    omar = db.get_messages_since("omar", 0)
    assert [m["text"] for m in omar] == ["to group"]   # no private msg leak


def test_offline_member_gets_missed_group_messages_once():
    make_users("ali", "sara", "omar")
    gid = db.create_group("team", "ali", ["sara", "omar"])
    first, _ = db.save_message("g1", "ali", "before", group_id=gid)
    # omar goes offline here, having seen up to `first`
    db.save_message("g2", "ali", "missed 1", group_id=gid)
    db.save_message("g3", "sara", "missed 2", group_id=gid)
    db.save_message("g2", "ali", "missed 1", group_id=gid)  # resend: duplicate
    got = db.get_messages_since("omar", first)
    assert [m["text"] for m in got] == ["missed 1", "missed 2"]


# ---------- persistence ----------

def test_messages_survive_a_restart():
    make_users("ali", "sara")
    db.save_message("m1", "ali", "keep me", recipient="sara")
    db.init_db()    # what the server does again on startup
    assert [m["text"] for m in db.get_messages_since("sara", 0)] == ["keep me"]