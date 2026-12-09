# server/ws_handler.py - WebSocket endpoint and message handling
import logging
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from server import connections
from server import fake_db as db   # TODO: swap to B's real module when ready

router = APIRouter()
log = logging.getLogger("ws")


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
    user = db.verify_token(token)
    if user is None:
        await websocket.close(code=4401)      # invalid token
        return
    connections.add(user, websocket)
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


async def dispatch(user, ws, data):
    kind = data.get("type")
    if kind == "chat":
        await handle_chat(user, ws, data)
    elif kind == "sync":
        await handle_sync(user, ws, data)
    else:
        await safe_send(user, ws, {"type": "error", "detail": f"unknown type {kind}"})


async def handle_chat(user, ws, data):
    try:
        cid, to, text = data["client_msg_id"], data["to"], data["text"]
    except KeyError:
        await safe_send(user, ws, {"type": "error", "detail": "missing field"})
        return
    is_group = bool(data.get("is_group", False))

    # 1) save (only once per client_msg_id)  2) ack  3) deliver
    msg, is_new = db.save_message(user, to, is_group, text, cid)
    await safe_send(user, ws, {"type": "ack", "client_msg_id": cid,
                               "server_id": msg["server_id"], "ts": msg["ts"]})
    if not is_new:
        return                                # resend of an old message: ack only

    out = {"type": "message", **msg}
    if is_group:                              # group: send to every online member
        for member in db.get_group_members(to):
            sock = connections.get(member)
            if member != user and sock:
                await safe_send(member, sock, out)
    else:
        sock = connections.get(to)
        if sock:
            await safe_send(to, sock, out)


async def handle_sync(user, ws, data):
    last = int(data.get("last_seen_id", 0))
    await safe_send(user, ws, {"type": "history",
                               "messages": db.get_messages_since(user, last)})