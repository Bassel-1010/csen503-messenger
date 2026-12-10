# server/metrics.py - counters, GET /metrics and GET /dashboard (Person D)
import time

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

from server import connections

router = APIRouter()

_start = time.time()
_HTTP_ACTIVE_WINDOW = 5   # an HTTP user counts as "connected" if they polled in the last 5 s

# One bucket per protocol. HTTP has no open connection, so "active" is derived from recent polls.
_stats = {
    "ws":   {"opened": 0, "messages": 0, "bytes": 0},
    "http": {"opened": 0, "messages": 0, "bytes": 0},
}
_http_last_poll = {}      # username -> time of last poll


def connection_opened(protocol):
    _stats[protocol]["opened"] += 1


def connection_closed(protocol):
    pass                  # WebSocket active count comes from connections.count(), so nothing to do


def message_processed(protocol, num_bytes):
    _stats[protocol]["messages"] += 1
    _stats[protocol]["bytes"] += num_bytes


def http_poll_seen(user):
    """Called on every poll so we know which HTTP users are active."""
    _http_last_poll[user] = time.time()


@router.get("/metrics")
def metrics():
    now = time.time()
    uptime = max(now - _start, 1e-9)
    http_active = sum(1 for t in _http_last_poll.values() if now - t <= _HTTP_ACTIVE_WINDOW)
    ws_active = connections.count()
    total = _stats["ws"]["messages"] + _stats["http"]["messages"]
    return {
        "active_connections": ws_active + http_active,
        "total_messages": total,
        "messages_per_second": round(total / uptime, 3),
        "uptime_s": round(uptime, 1),
        "bytes_received": _stats["ws"]["bytes"] + _stats["http"]["bytes"],
        "per_protocol": {
            "ws":   {"active": ws_active,   "messages": _stats["ws"]["messages"],   "bytes": _stats["ws"]["bytes"]},
            "http": {"active": http_active, "messages": _stats["http"]["messages"], "bytes": _stats["http"]["bytes"]},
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
      + card("Bytes received", m.bytes_received);
    protoEl.innerHTML = Object.entries(m.per_protocol).map(([p, s]) =>
      card(p === "ws" ? "WebSocket" : "HTTP polling",
           s.active + " active · " + s.messages + " msgs · " + s.bytes + " B")).join("");
  } catch (e) {}
}
tick(); setInterval(tick, 1000);
</script></body></html>"""


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard():
    return DASHBOARD
