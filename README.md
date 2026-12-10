# csen503-messenger

A chat app for phones and laptops on the same Wi-Fi. One Python server, one HTML page, two ways to carry messages:
**WebSocket** (the server pushes) and **HTTP polling** (the phone asks every second). Both use the same database,
so a WebSocket user and an HTTP user can chat with each other. Extra features: accounts with saved history, and group chat.

## Installation and Running

1. Install Python 3.10 or newer.
2. Clone the repo: `git clone <repo-url>` then `cd <repo-folder>`.
3. Create a virtual environment: `python -m venv .venv`.
4. Activate it: `.venv\Scripts\activate` (Mac/Linux: `source .venv/bin/activate`).
5. Install dependencies: `pip install -r requirements.txt`.
6. Start the server: `python -m server.main` (listens on `0.0.0.0:8000`; see the end of `server/main.py`).
7. Find the laptop's IP: run `ipconfig` and read "IPv4 Address" (Mac/Linux: `ip a`).
8. On each phone, connect to the same Wi-Fi and open `http://<laptop-ip>:8000`.
9. If the phone cannot connect, allow Python through Windows Firewall (Private networks).
   Avoid university Wi-Fi: it often blocks device-to-device traffic. A phone hotspot works.

The database file `chat.db` is created automatically on first start. Delete it to start from scratch.

## How to use

1. **Create an account:** type a username and a password (4+ characters), tap *Create account*. Next time tap *Log in*.
2. **Start a chat:** tap *New chat* and type a username. Users already registered also appear in the top bar.
3. **Create a group:** tap *New group*, type a name, then the usernames to add, separated by commas.
   Members see the group appear automatically the first time it receives a message, or after a reload.
4. **Send a message:** pick a chat in the top bar, type, tap *Send*. Each chat has its own separate log.
5. **Switch protocol:** the button in the header toggles *WebSocket* and *HTTP*. The dot is green when connected, red when reconnecting.
6. **Lost connection:** turn Wi-Fi off and on. Messages sent meanwhile are kept and sent again once reconnected, with no loss and no duplicates.
7. **Dashboard:** on the laptop open `http://localhost:8000/dashboard` (raw numbers at `/metrics`).

## Demo script (5 minutes, in the order the TA checks)

Phones are A, B, C, D (one per member). Accounts already exist: everyone is logged in before the slot starts.

**Before the slot (same laptop, phones and hotspot as on the day)**
1. Every phone: screen auto-lock to 10 minutes. Laptop plugged in, sleep off.
2. Laptop joins the hotspot, then `python -m server.main`. Find the IP with `ipconfig` (IPv4 Address).
3. Laptop browser: `http://<laptop-ip>:8000/dashboard` (keep it visible to the TA). Each phone: `http://<laptop-ip>:8000`, log in.
4. Dry run once: dashboard shows 4 active connections; one message A to B arrives.

**During the slot**
1. *Connect (0:00):* dashboard shows 4 active. A closes the tab and opens it again: count goes 4, 3, 4.
2. *Simultaneous clients:* A stays silent, B sends to C. A laptop tab logs in as a new user while B and C chat. B and C press Send at the same moment: both arrive.
3. *Bi-directional:* one message around the circle A to B to C to D to A, then a short B/C back-and-forth; D shows none of it.
4. *Separate chat logs:* on A, switch between the chats with B and C; each shows only its own messages.
5. *Encapsulation:* TA types the special-character message (Arabic, quotes, `{}`, `|`, `\`, `\n`, several lines with Shift+Enter, or Enter on a phone). It arrives exactly as typed. Then a few quick sends.
6. *Offline sync, no loss, no duplicates:* B turns on airplane mode; A sends `1`, `2`, `3`; B turns it off without touching the app. `1 2 3` appear by themselves, no gaps, no repeats.
7. *Closed socket:* C closes the tab during a chat. A and B keep chatting; the dashboard count drops by 1 within about 6 s.
8. *Metrics:* point at the dashboard while sending: messages/second and the chart rise, then fall back.
9. *Two protocols:* tap the *WebSocket* button on B to switch to *HTTP*; repeat a send, a receive and a short airplane-mode test. Explain: WebSocket pushes, HTTP polls every 1 s (report, section 2).
10. *Extra features:* register a new user and try a wrong password; log that user in on a second device (full history); restart the server (Ctrl+C, then `python -m server.main`): no message lost. Group of A, B, C: send, put B in airplane mode, send again, bring B back (each message once); group messages never appear in one-to-one chats.

## Folder structure

```
server/
  main.py         creates the app, serves the page, connects all routers
  ws_handler.py   Protocol 1: WebSocket endpoint /ws
  http_api.py     Protocol 2: POST /api/send and GET /api/poll
  auth.py         /register, /login, tokens
  groups.py       /users, /groups
  db.py           SQLite database
  connections.py  who is online
  metrics.py      counters, /metrics, /dashboard
client/
  index.html      the whole phone UI
  dashboard.html  live server metrics page (served at /dashboard)
  js/             auth.js, ws_client.js, http_client.js
tests/
  test_db.py, test_ws.py, test_http.py, test_encapsulation.py   unit tests (run: python -m pytest)
  load_test.py             performance tests (run: python tests/load_test.py localhost:8000)
docs/
  contract.md, report.md, results_performance.md, results_scalability.md
```

## Tests

- Unit tests: `python -m pytest`
- Performance: start the server, then `python tests/load_test.py <laptop-ip>:8000`. It writes `docs/results_performance.md` and `docs/results_chart.png`.
- Scalability only, 3 runs per level: `python tests/load_test.py <laptop-ip>:8000 --only scale --runs 3`. It writes `docs/results_scalability.md` and `docs/results_scalability.png`.
