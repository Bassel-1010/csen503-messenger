## A: WebSocket message formats
### Client to server
| type | fields | example |
|---|---|---|
| chat | client_msg_id, to, is_group, text, ts | {"type":"chat","client_msg_id":"uuid","to":"bob","is_group":false,"text":"hi","ts":1733750000.0} |
| sync | last_seen_id | {"type":"sync","last_seen_id":42} |

### Server to client
| type | fields | purpose |
|---|---|---|
| ack | client_msg_id, server_id, ts | server stored the message |
| message | server_id, from, to, is_group, text, ts | live delivery |
| history | messages (list of message objects) | reply to sync |
| error | detail | bad input |

### Reliability rules
- Every chat has a client-generated client_msg_id.
- Server saves a message only once per client_msg_id; a repeat just gets the ack again.
- Client keeps a message in `pending` until the ack arrives; pending messages are resent after reconnect.
- Client ignores a `message` whose server_id it already displayed.
- Order on server: save, then ack, then deliver.

### Functions I need from B (database)
- verify_token(token) -> username or None
- save_message(sender, to, is_group, text, client_msg_id) -> (msg_dict, is_new)
- get_group_members(group_id) -> list of usernames
- get_messages_since(user, last_id) -> list of msg_dicts