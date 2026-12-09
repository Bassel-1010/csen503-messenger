"""
db.py - SQLite persistence layer (abdelrahman).

"""
import sqlite3
import time

DB_PATH = "chat.db"


def _conn():
    """Open a new connection per call (safe with FastAPI's threads)."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row          # rows behave like dicts
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Create all tables if they don't exist. Call once at server startup."""
    with _conn() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            username      TEXT PRIMARY KEY,
            password_hash TEXT NOT NULL,
            created_at    REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS tokens (
            token      TEXT PRIMARY KEY,
            username   TEXT NOT NULL REFERENCES users(username),
            created_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS groups (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            name       TEXT NOT NULL,
            created_by TEXT NOT NULL REFERENCES users(username),
            created_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS group_members (
            group_id INTEGER NOT NULL REFERENCES groups(id),
            username TEXT    NOT NULL REFERENCES users(username),
            PRIMARY KEY (group_id, username)
        );
        CREATE TABLE IF NOT EXISTS messages (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,  -- server order
            client_msg_id TEXT NOT NULL UNIQUE,               -- blocks duplicates
            sender        TEXT NOT NULL REFERENCES users(username),
            recipient     TEXT REFERENCES users(username),    -- NULL for group msg
            group_id      INTEGER REFERENCES groups(id),      -- NULL for 1-to-1
            text          TEXT NOT NULL,
            ts            REAL NOT NULL
        );
        """)


# ---------- users ----------

def create_user(username, password_hash):
    """Return True if created, False if the username already exists."""
    try:
        with _conn() as c:
            c.execute("INSERT INTO users VALUES (?, ?, ?)",
                      (username, password_hash, time.time()))
        return True
    except sqlite3.IntegrityError:
        return False


def get_user(username):
    """Return dict {username, password_hash} or None."""
    with _conn() as c:
        row = c.execute("SELECT * FROM users WHERE username = ?",
                        (username,)).fetchone()
    return dict(row) if row else None


def list_users():
    """Return a list of all usernames."""
    with _conn() as c:
        return [r["username"] for r in
                c.execute("SELECT username FROM users ORDER BY username")]


# ---------- tokens ----------

def save_token(token, username):
    with _conn() as c:
        c.execute("INSERT INTO tokens VALUES (?, ?, ?)",
                  (token, username, time.time()))


def get_username_by_token(token):
    """Return the username owning this token, or None if invalid."""
    with _conn() as c:
        row = c.execute("SELECT username FROM tokens WHERE token = ?",
                        (token,)).fetchone()
    return row["username"] if row else None


# ---------- groups ----------

def create_group(name, creator, members):
    """Create a group; creator is always a member. Return the group id."""
    with _conn() as c:
        cur = c.execute("INSERT INTO groups (name, created_by, created_at) "
                        "VALUES (?, ?, ?)", (name, creator, time.time()))
        gid = cur.lastrowid
        for m in set(members) | {creator}:
            c.execute("INSERT INTO group_members VALUES (?, ?)", (gid, m))
    return gid


def get_user_groups(username):
    """Return [{id, name}] for groups the user belongs to."""
    with _conn() as c:
        rows = c.execute(
            "SELECT g.id, g.name FROM groups g "
            "JOIN group_members gm ON gm.group_id = g.id "
            "WHERE gm.username = ?", (username,)).fetchall()
    return [dict(r) for r in rows]


def get_group_members(group_id):
    """Return a list of usernames in the group."""
    with _conn() as c:
        return [r["username"] for r in c.execute(
            "SELECT username FROM group_members WHERE group_id = ?",
            (group_id,))]


# ---------- messages ----------

def save_message(client_msg_id, sender, text, recipient=None, group_id=None):
    """
    Store a message. Returns (id, is_new).
    If client_msg_id was already saved (a resend after reconnect), nothing is
    inserted and the ORIGINAL id is returned with is_new=False.
    Callers: always ack, but only deliver to recipients when is_new is True.
    """
    try:
        with _conn() as c:
            cur = c.execute(
                "INSERT INTO messages "
                "(client_msg_id, sender, recipient, group_id, text, ts) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (client_msg_id, sender, recipient, group_id, text, time.time()))
            return cur.lastrowid, True
    except sqlite3.IntegrityError:           # UNIQUE(client_msg_id) hit
        with _conn() as c:
            row = c.execute("SELECT id FROM messages WHERE client_msg_id = ?",
                            (client_msg_id,)).fetchone()
        return row["id"], False


def get_messages_since(username, last_id):
    """
    All messages with id > last_id that this user may see:
    sent by them, sent to them (1-to-1), or sent to a group they belong to.
    """
    with _conn() as c:
        rows = c.execute(
            "SELECT * FROM messages WHERE id > ? AND ("
            "  sender = ? OR recipient = ? OR group_id IN "
            "  (SELECT group_id FROM group_members WHERE username = ?)"
            ") ORDER BY id", (last_id, username, username, username)).fetchall()
    return [dict(r) for r in rows]
