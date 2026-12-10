# CSEN 503 Messenger: design report

Team: <names and IDs> | Demo: <date>

## 1. Architecture
- One laptop runs a FastAPI server (Python) and SQLite database. Phones open one HTML page in their browser, so no app is installed.
- Two protocols carry the same JSON chat messages: **WebSocket** (`/ws`) and **HTTP polling** (`/api/send`, `/api/poll`). Both write to the same database, so users on different protocols can chat.
- <Insert one simple diagram: phones -> Wi-Fi router -> laptop (server + database)>

## 2. Design decisions per layer
**Link / Network**
- All devices join the same Wi-Fi LAN and talk to the laptop's private IPv4 address (e.g. 192.168.x.x).
- The server listens on `0.0.0.0:8000`, so it accepts connections on every network interface, not only localhost.
- A phone hotspot is used for the demo because university Wi-Fi often blocks device-to-device traffic (client isolation).

**Transport**
- Both protocols run over **TCP**: reliable, ordered delivery inside one connection.
- TCP cannot protect against a dropped Wi-Fi connection, so reliability is added in the application:
  - *No loss:* the sender keeps each message in a `pending` list until the server's `ack` arrives, and resends after reconnecting.
  - *No duplicates:* every message has a client-made `client_msg_id` with a UNIQUE constraint in the database. A resend is not stored again and only gets the ack again. The client also ignores a `server_id` it already showed.
  - *Offline sync:* on (re)connect the client sends `last_seen_id`; the server returns every message after it.
- A closed socket never crashes the server: `try/except WebSocketDisconnect` plus `finally` removes the user, and a reconnect is not removed by its old socket's cleanup.

**Application**
- Messages are JSON (encapsulation). Fields below:

| type | direction | main fields | purpose |
|---|---|---|---|
| chat | client to server | client_msg_id, to, is_group, text | send a message |
| ack | server to client | client_msg_id, server_id | message stored |
| message | server to client | server_id, from, to, is_group, text, ts | live delivery |
| sync | client to server | last_seen_id | ask for missed messages |
| history | server to client | messages | reply to sync |

- WebSocket: one connection stays open and the **server pushes** messages immediately.
- HTTP polling: the phone sends a new request every second (`GET /api/poll?since=N`) and **pulls** new messages; sending uses `POST /api/send`.
- Each chat keeps its own message log in the page, so logs of different users and groups never mix.

## 3. Extra features
- **Accounts and saved history:** `/register` and `/login` with bcrypt-hashed passwords and a random token. History is stored in SQLite and also provides the offline sync.
- **Group chat:** `POST /groups` creates a group. A group message is saved once, then sent to each online member; offline members get it through `sync` when they reconnect.
- **Metrics dashboard:** `/dashboard` shows active connections, total messages, messages per second and per-protocol counts, updated every second.

## 4. Performance results
Test method: `tests/load_test.py`, run on <laptop / Wi-Fi>. Sender and receiver run on the same machine so one clock measures "send until the recipient has the message".

**4.1 Latency, WebSocket vs HTTP polling (<100> messages each)**

| Protocol | avg (ms) | median (ms) | p95 (ms) |
|---|---|---|---|
| WebSocket | <> | <> | <> |
| HTTP polling (1 s) | <> | <> | <> |

- <One sentence: HTTP waits for the next poll, so on average about half the polling interval is added.>

**4.2 Scalability (WebSocket, ack round trip)**

| Clients | avg (ms) | p95 (ms) | throughput (msg/s) |
|---|---|---|---|
| 1 | <> | <> | <> |
| 10 | <> | <> | <> |
| 50 | <> | <> | <> |
| 100 | <> | <> | <> |

- <One sentence on how latency grows with the number of clients.>

**4.3 Group chat (extra feature)**

| Members | avg per member (ms) | last member avg (ms) |
|---|---|---|
| 2 | <> | <> |
| 5 | <> | <> |
| 10 | <> | <> |

- <One sentence on whether group size matters.>
- <Paste `docs/results_chart.png` here.>

## 5. Limitations
- No encryption (plain HTTP and WS); fine for a LAN demo, but a real system needs HTTPS and WSS.
- Single server and one SQLite file: no horizontal scaling.
- HTTP polling wastes requests when nobody is talking and adds up to 1 s delay.
- Tokens never expire and there is no "typing" or read-receipt feature.
- A group is only listed on another member's phone after a reload or the first message.
