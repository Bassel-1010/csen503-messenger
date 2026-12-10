# server/http_api.py - Protocol 2: chat over plain HTTP requests (Person C)
import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from server import connections, db, metrics
from server.auth import current_user
from server.ws_handler import safe_send, to_wire

router = APIRouter(prefix="/api")


class Chat(BaseModel):
    client_msg_id: str
    to: str | int            # username, or numeric group id
    is_group: bool = False
    text: str


@router.post("/send")
async def send(msg: Chat, user: str = Depends(current_user)):
    metrics.message_processed("http", len(msg.model_dump_json()))
    start = time.perf_counter()
    # Check the target first, so a bad one gives a clear error.
    if msg.is_group:
        to = int(msg.to)
        members = db.get_group_members(to)
        if user not in members:
            raise HTTPException(403, "You are not in that group")
        targets = {"group_id": to}
    else:
        to = str(msg.to)
        if not db.get_user(to):
            raise HTTPException(404, f"No user called {to}")
        members, targets = [to], {"recipient": to}

    # A repeated client_msg_id is not stored again (no duplicates).
    msg_id, is_new = db.save_message(msg.client_msg_id, user, msg.text, **targets)
    now = time.time()

    # Push to anyone on WebSocket, so both protocols can chat together.
    if is_new:
        out = {"type": "message", "server_id": msg_id, "from": user, "to": to,
               "is_group": msg.is_group, "text": msg.text, "ts": now}
        for member in members:
            sock = connections.get(member)
            if member != user and sock:
                await safe_send(member, sock, out)

    metrics.record_latency("http", time.perf_counter() - start)   # save + push (the ack is the reply)
    return {"type": "ack", "client_msg_id": msg.client_msg_id, "server_id": msg_id, "ts": now}


@router.get("/poll")
def poll(since: int = 0, user: str = Depends(current_user)):
    metrics.http_poll_seen(user)
    rows = db.get_messages_since(user, since)
    return {"type": "history", "messages": [to_wire(r) for r in rows]}
