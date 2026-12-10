# server/connections.py - registry of currently online users
_online = {}   # username -> WebSocket


def add(user, ws):
    """Register a user's open socket."""
    _online[user] = ws


def remove(user, ws=None):
    """Remove a user. If ws is given, only remove it if it is still the
    CURRENT socket, so an old socket's cleanup cannot delete a newer reconnect."""
    if ws is None or _online.get(user) is ws:
        _online.pop(user, None)


def get(user):
    """Return the user's socket, or None if offline."""
    return _online.get(user)


def count():
    """Number of online users (D's metrics can use this)."""
    return len(_online)