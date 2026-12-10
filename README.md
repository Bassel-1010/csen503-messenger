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
  contract.md, report.md, results_performance.md
```

## Tests

- Unit tests: `python -m pytest`
- Performance: start the server, then `python tests/load_test.py <laptop-ip>:8000`. It writes `docs/results_performance.md` and `docs/results_chart.png`.
