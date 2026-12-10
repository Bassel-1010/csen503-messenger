# CSEN 503 Messenger: design report

Team: Abdelrahman Hossam: 64-7630, Bassel Waleed: 64-1885, Yousef Sherif: 64-3819, Mahmoud Zaki: 61-35212 | Demo: 17-12-2026

## 1. Architecture
- One laptop runs a FastAPI server (Python) and SQLite database. Phones open one HTML page in their browser, so no app is installed.
- Two protocols carry the same JSON chat messages: **WebSocket** (`/ws`) and **HTTP polling** (`/api/send`, `/api/poll`). Both write to the same database, so users on different protocols can chat.
![diagram](architecture_diagram.png)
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
- Messages are JSON (encapsulation), so quotes, braces, Arabic and line breaks are escaped automatically and each message is exactly one JSON object.

*Protocol 1: WebSocket* (`/ws?token=...`): one connection stays open and the **server pushes** each message immediately.

| type | direction | main fields | purpose |
|---|---|---|---|
| chat | client to server | client_msg_id, to, is_group, text | send a message |
| ack | server to client | client_msg_id, server_id | message stored |
| message | server to client | server_id, from, to, is_group, text, ts | live delivery |
| sync | client to server | last_seen_id | ask for missed messages |
| history | server to client | messages | reply to sync |

*Protocol 2: HTTP polling* (`/api/...`): no open connection; the **phone pulls** with a new request every second. Every request carries the header `Authorization: Bearer <token>`.

| request | sent by phone | reply (200) | meaning |
|---|---|---|---|
| `POST /api/send` | JSON body: client_msg_id, to, is_group, text | `ack`: client_msg_id, server_id, ts | store one message (same ack as WebSocket) |
| `GET /api/poll?since=N` | N = highest server_id the phone already has | `history`: list of `message` objects | every message I sent or received with id > N, oldest first |

- Error replies: `401` bad or missing token (phone returns to login), `403` not a member of that group, `404` no such user, `422` malformed request.
- Rules on the phone (`http_client.js`):
    - Sending: messages wait in a `pending` list and are sent one at a time, in order; one leaves the list only on `200`. On a network error it stays and is retried before the next poll, so nothing is lost.
    - Polling: the next poll starts 1 s after the previous one *finishes*, so requests never overlap.
    - `since` moves to the largest server_id received, so a message is never fetched twice; after being offline, the next poll simply returns everything missed.

*How the two protocols differ* (bytes measured with the chat page in Edge through a byte-counting relay: 30 s idle, then 20 messages of 10 characters; headers included):

| | WebSocket | HTTP polling |
|---|---|---|
| Who starts delivery | server pushes as soon as the message is stored | phone asks every 1 s |
| Connection | one TCP connection stays open; small frames (2-14 B header) | request + reply each time; full HTTP headers on every one |
| Delay to recipient (4.1) | immediate (median 14 ms) | waits for the next poll (median 542 ms, up to 1 s) |
| Bytes per message sent (send + confirmation) | ~120 B | ~1,100 B |
| Traffic while idle | ~0.3 KB/min (ping every 3 s) | ~48 KB/min (60 empty polls) |
| Dropped phone detected | no ping reply: socket closed in ~6 s | no poll for 5 s: counted as gone |
| Missed messages after offline | `sync` with last_seen_id | next poll with `since` (same idea) |
| Strength | fast and light | simplest; plain HTTP passes any firewall or proxy |

- Each chat keeps its own message log in the page, so logs of different users and groups never mix.

## 3. Extra features
- **Accounts and saved history:** `/register` and `/login` with bcrypt-hashed passwords and a random token. History is stored in SQLite and also provides the offline sync.
- **Group chat:** `POST /groups` creates a group. A group message is saved once, then sent to each online member; offline members get it through `sync` when they reconnect.
- **Metrics dashboard:** `/dashboard` shows active connections, total messages, messages per second and per-protocol counts, updated every second.

## 4. Performance results
Test method: `tests/load_test.py`, run on the laptop against its own address. Sender and receiver run on the same machine so one clock measures "send until the recipient has the message".

**4.1 Latency, WebSocket vs HTTP polling (100 messages each)**

| Protocol | avg (ms) | median (ms) | p95 (ms) | max (ms) |
|---|---|---|---|---|
| WebSocket | 111.8 | 14.1 | 894.2 | 2122.1 |
| HTTP polling (1 s) | 631.8 | 542.4 | 1015.4 | 8180.5 |

- HTTP polling is slower because the phone waits up to 1 second for the next poll; WebSocket delivers immediately.

**4.2 Scalability (WebSocket, ack round trip)**

| Clients | ack round trip avg (ms) | p95 (ms) | max (ms) | throughput (msg/s) |
|---|---|---|---|---|
| 1 | 28.1 | 51.1 | 51.1 | 12 |
| 10 | 58.6 | 85.3 | 131.6 | 93 |
| 50 | 939.3 | 2830.7 | 4868.2 | 50 |
| 100 | 916.6 | 1253.3 | 1463.7 | 100 |

- Latency stays low up to 10 clients, then jumps at 50 clients and fluctuates after that.

**4.3 Group chat (extra feature)**

| Group size | avg per member (ms) | last member avg (ms) | last member p95 (ms) |
|---|---|---|---|
| 2 | 10.5 | 10.5 | 13.7 |
| 5 | 10.9 | 11.1 | 15.6 |
| 10 | 12.3 | 12.8 | 15.7 |

- Group size only causes a small difference.
![results chart](results_chart.png)

## 5. Limitations
- No encryption (plain HTTP and WS); fine for a LAN demo, but a real system needs HTTPS and WSS.
- Single server and one SQLite file: no horizontal scaling.
- HTTP polling wastes requests when nobody is talking and adds up to 1 s delay.
- Tokens never expire and there is no "typing" or read-receipt feature.
- A group is only listed on another member's phone after a reload or the first message.
