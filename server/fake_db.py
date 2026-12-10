# server/fake_db.py - TEMPORARY in-memory stand-in until B's database is ready
import time

_messages = []          # message dicts; index + 1 equals server_id
_seen = {}              # client_msg_id -> server_id
_groups = {"g1": ["alice", "bob", "carol"]}


def verify_token(token):
    """Fake: the token IS the username."""
    return token or None


def save_message(sender, to, is_group, text, client_msg_id):
    """Returns (message, is_new). A repeated client_msg_id is not stored again."""
    if client_msg_id in _seen:
        return _messages[_seen[client_msg_id] - 1], False
    msg = {"server_id": len(_messages) + 1, "from": sender, "to": to,
           "is_group": is_group, "text": text, "ts": time.time()}
    _messages.append(msg)
    _seen[client_msg_id] = msg["server_id"]
    return msg, True


def get_group_members(group_id):
    return _groups.get(group_id, [])


def get_messages_since(user, last_id):
    out = []
    for m in _messages:
        if m["server_id"] <= last_id:
            continue
        if m["from"] == user or m["to"] == user or \
           (m["is_group"] and user in _groups.get(m["to"], [])):
            out.append(m)
    return out