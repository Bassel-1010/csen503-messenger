# server/metrics.py - counters, GET /metrics and GET /dashboard (Person D)
import threading
import time
from collections import deque

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

from server import connections

router = APIRouter()

_start = time.time()
_HTTP_ACTIVE_WINDOW = 5   # an HTTP user counts as "connected" if they polled in the last 5 s
_RATE_WINDOW = 10         # messages/second is measured over the last 10 s, so it reacts to bursts

# One bucket per protocol. HTTP has no open connection, so "active" is derived from recent polls.
# "bytes" = size of chat messages received; "bytes_sent" = everything the server sent on that protocol.
_stats = {
    "ws":   {"opened": 0, "closed": 0, "messages": 0, "bytes": 0, "bytes_sent": 0},
    "http": {"opened": 0, "closed": 0, "messages": 0, "bytes": 0, "bytes_sent": 0},
}
_http_last_poll = {}      # username -> time of last poll (only users counted as connected)
_http_lock = threading.Lock()   # /api/poll runs in a worker thread, /metrics on the event loop
_recent = deque()         # arrival time of each message in the last _RATE_WINDOW seconds, oldest first
_LATENCY_SAMPLES = 100    # average latency over the last 100 messages of each protocol
_latency_ms = {"ws": deque(maxlen=_LATENCY_SAMPLES), "http": deque(maxlen=_LATENCY_SAMPLES)}


def _drop_old(now):
    """Remove timestamps older than the window from the left (oldest) end."""
    while _recent and now - _recent[0] > _RATE_WINDOW:
        _recent.popleft()


def _protocol_of(scope):
    """Which chat protocol a request belongs to, or None for pages, JS files and /metrics."""
    if scope["type"] == "websocket" and scope["path"] == "/ws":
        return "ws"
    if scope["type"] == "http" and scope["path"].startswith("/api/"):
        return "http"
    return None


class TrafficCounter:
    """ASGI middleware: sits between the app and the network and counts every byte the server sends
    on /ws and /api/... (acks, pushed messages, sync/poll replies), without touching the handlers."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        protocol = _protocol_of(scope)
        if protocol is None:
            return await self.app(scope, receive, send)

        async def counting_send(message):
            if message["type"] == "websocket.send":            # one WebSocket frame
                data = message.get("bytes") or (message.get("text") or "").encode()
                _stats[protocol]["bytes_sent"] += len(data)
            elif message["type"] == "http.response.body":      # (part of) an HTTP response body
                _stats[protocol]["bytes_sent"] += len(message.get("body", b""))
            await send(message)                                # then really send it

        await self.app(scope, receive, counting_send)


def connection_opened(protocol):
    _stats[protocol]["opened"] += 1


def connection_closed(protocol):
    _stats[protocol]["closed"] += 1


def _http_sweep(now):
    """HTTP has no socket to close: a user who has not polled for _HTTP_ACTIVE_WINDOW seconds
    counts as disconnected. Call with _http_lock held."""
    for user, last in list(_http_last_poll.items()):
        if now - last > _HTTP_ACTIVE_WINDOW:
            del _http_last_poll[user]
            connection_closed("http")


def record_latency(protocol, seconds):
    """Server latency of one chat message: from receiving it to having saved it, acked it and
    pushed it to the online recipients. A full deque drops its oldest sample automatically."""
    _latency_ms[protocol].append(seconds * 1000)


def _avg(values):
    return round(sum(values) / len(values), 2) if values else 0


def message_processed(protocol, num_bytes):
    _stats[protocol]["messages"] += 1
    _stats[protocol]["bytes"] += num_bytes
    now = time.time()
    _recent.append(now)
    _drop_old(now)


def http_poll_seen(user):
    """Called on every poll so we know which HTTP users are active."""
    now = time.time()
    with _http_lock:
        _http_sweep(now)                   # first close users who timed out (maybe this one)
        if user not in _http_last_poll:    # first poll, or back after a timeout: a new connection
            connection_opened("http")
        _http_last_poll[user] = now


# async so it runs on the same event loop as the WebSocket/HTTP handlers that update the counters:
# no two threads ever touch _recent at the same time.
@router.get("/metrics")
async def metrics():
    now = time.time()
    uptime = max(now - _start, 1e-9)
    _drop_old(now)
    window = min(_RATE_WINDOW, uptime)   # right after start-up the window is shorter than 10 s
    with _http_lock:
        _http_sweep(now)
        http_active = len(_http_last_poll)   # after the sweep, everyone left polled recently
    ws_active = connections.count()
    total = _stats["ws"]["messages"] + _stats["http"]["messages"]
    return {
        "active_connections": ws_active + http_active,
        "total_messages": total,
        "messages_per_second": round(len(_recent) / window, 2),   # live: last 10 s only
        "uptime_s": round(uptime, 1),
        "bytes_received": _stats["ws"]["bytes"] + _stats["http"]["bytes"],
        "bytes_sent": _stats["ws"]["bytes_sent"] + _stats["http"]["bytes_sent"],
        "avg_latency_ms": _avg([*_latency_ms["ws"], *_latency_ms["http"]]),
        "connections_closed": _stats["ws"]["closed"] + _stats["http"]["closed"],
        "per_protocol": {
            p: {"active": ws_active if p == "ws" else http_active, "opened": s["opened"],
                "closed": s["closed"], "messages": s["messages"],
                "bytes": s["bytes"], "bytes_sent": s["bytes_sent"], "avg_latency_ms": _avg(_latency_ms[p])}
            for p, s in _stats.items()
        },
    }


DASHBOARD = """<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Messenger dashboard</title>
<style>
body{font:18px system-ui,sans-serif;margin:24px;background:#eef3f6;color:#132b3a}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px}
.card{background:#fff;border-radius:12px;padding:16px}
.card b{display:block;font-size:34px}
h2{margin:24px 0 8px}
</style></head><body>
<h1>Messenger dashboard</h1>
<div class="grid" id="top"></div>
<h2>Per protocol</h2>
<div class="grid" id="proto"></div>
<script>
const topEl = document.getElementById("top"), protoEl = document.getElementById("proto");
const card = (label, value) => `<div class="card">${label}<b>${value}</b></div>`;
async function tick() {
  try {
    const m = await (await fetch("/metrics")).json();
    topEl.innerHTML = card("Active connections", m.active_connections) + card("Total messages", m.total_messages)
      + card("Messages / second", m.messages_per_second) + card("Uptime (s)", m.uptime_s)
      + card("Bytes received", m.bytes_received) + card("Bytes sent", m.bytes_sent)
      + card("Avg latency (ms)", m.avg_latency_ms) + card("Connections closed", m.connections_closed);
    protoEl.innerHTML = Object.entries(m.per_protocol).map(([p, s]) =>
      card(p === "ws" ? "WebSocket" : "HTTP polling",
           s.active + " active · " + s.opened + " opened · " + s.closed + " closed · " + s.messages + " msgs · " + s.bytes + " B in · " + s.bytes_sent + " B out · "
           + s.avg_latency_ms + " ms")).join("");
  } catch (e) {}
}
tick(); setInterval(tick, 1000);
</script></body></html>"""


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard():
    return DASHBOARD
