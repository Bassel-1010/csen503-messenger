# server/ws_handler.py - WebSocket endpoint and message handling
import logging
import time
import json
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from server import connections, metrics
from server import db            # B's real database

router = APIRouter()
log = logging.getLogger("ws")


def to_wire(row):
    """Convert one of B's message rows into the message format in docs/contract.md."""
    is_group = row["group_id"] is not None
    return {"server_id": row["id"],
            "from": row["sender"],
            "to": row["group_id"] if is_group else row["recipient"],
            "is_group": is_group,
            "text": row["text"],
            "ts": row["ts"]}


async def safe_send(user, ws, payload):
    """Send JSON; a dead socket never raises into the caller or blocks others."""
    try:
        await ws.send_json(payload)
        return True
    except Exception:
        connections.remove(user, ws)
        return False


@router.websocket("/ws")
async def ws_endpoint(websocket: WebSocket, token: str = ""):
    await websocket.accept()
    user = db.get_username_by_token(token)
    if user is None:
        await websocket.close(code=4401)      # invalid token
        return
    connections.add(user, websocket)
    metrics.connection_opened("ws")
    log.info("%s connected", user)
    try:
        while True:
            data = await websocket.receive_json()
            await dispatch(user, websocket, data)
    except WebSocketDisconnect:
        log.info("%s disconnected", user)     # normal close
    except Exception as e:
        log.warning("error for %s: %s", user, e)
    finally:
        connections.remove(user, websocket)   # always runs, even after errors
        metrics.connection_closed("ws")

async def dispatch(user, ws, data):
    kind = data.get("type")
    if kind == "chat":
        metrics.message_processed("ws", len(json.dumps(data)))
        start = time.perf_counter()
        await handle_chat(user, ws, data)
        metrics.record_latency("ws", time.perf_counter() - start)   # save + ack + push
    elif kind == "sync":
        await handle_sync(user, ws, data)
    else:
        await safe_send(user, ws, {"type": "error", "detail": f"unknown type {kind}"})


async def handle_chat(user, ws, data):
    try:
        cid, to, text = str(data["client_msg_id"]), data["to"], data["text"]
    except KeyError:
        await safe_send(user, ws, {"type": "error", "detail": "missing field"})
        return
    is_group = bool(data.get("is_group", False))

    # 1) save (only once per client_msg_id)   2) ack   3) deliver
    try:
        if is_group:
            gid = int(to)
            members = db.get_group_members(gid)
            if user not in members:
                await safe_send(user, ws, {"type": "error", "detail": "not a group member"})
                return
            msg_id, is_new = db.save_message(cid, user, text, group_id=gid)
            to = gid
        else:
            msg_id, is_new = db.save_message(cid, user, text, recipient=to)
    except Exception as e:
        log.warning("could not save message from %s: %s", user, e)
        await safe_send(user, ws, {"type": "error", "detail": "could not save message"})
        return

    now = time.time()
    await safe_send(user, ws, {"type": "ack", "client_msg_id": cid,
                               "server_id": msg_id, "ts": now})
    if not is_new:
        return                                # resend of an old message: ack only

    out = {"type": "message", "server_id": msg_id, "from": user, "to": to,
           "is_group": is_group, "text": text, "ts": now}
    if is_group:                              # group: send to every online member
        for member in members:
            sock = connections.get(member)
            if member != user and sock:
                await safe_send(member, sock, out)
    else:
        sock = connections.get(to)
        if sock:
            await safe_send(to, sock, out)


async def handle_sync(user, ws, data):
    last = int(data.get("last_seen_id", 0))
    rows = db.get_messages_since(user, last)
    await safe_send(user, ws, {"type": "history",
                               "messages": [to_wire(r) for r in rows]})