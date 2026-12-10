## Transport Layer and WebSocket Protocol (Person A)

- **Why WebSocket:** one persistent, full-duplex TCP connection per user; the server pushes messages immediately, so there is no polling delay.
- **Transport:** TCP. Each online user has one socket stored in a registry (`server/connections.py`); the async server handles many clients at once.
- **Reliability (no loss, no duplication):**
  - Each message carries a client-generated `client_msg_id`.
  - Server order: save, then ack, then deliver.
  - The client keeps unacked messages in a `pending` list and resends them after reconnecting.
  - The server stores each `client_msg_id` once, and a repeat only gets a new ack.
  - The client ignores any `server_id` it has already displayed.
- **Reconnect and sync:** the client reconnects after 1 s, then sends `sync` with `last_seen_id`; the server replies with a `history` of everything missed.
- **Failure handling:** `try/except WebSocketDisconnect` plus `finally` removes a closed socket; `safe_send` stops one broken socket from affecting delivery to others.
- **Group chat delivery:** a group message is saved once and sent to each online member.

| type | direction | main fields | purpose |
|---|---|---|---|
| chat | client to server | client_msg_id, to, is_group, text | send a message |
| ack | server to client | client_msg_id, server_id | message stored |
| message | server to client | server_id, from, to, text | live delivery |
| sync | client to server | last_seen_id | ask for missed messages |
| history | server to client | messages | reply to sync |

- **Measurement (round-trip latency, 100 messages, send to ack):** localhost median <0.45> ms; Wi-Fi median <11.47> ms (p95 <24.75> ms). <One sentence: what this tells you, for example that the protocol overhead is negligible compared with Wi-Fi delay.>