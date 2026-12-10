# server/main.py - app entry point (D will extend this)
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from server import auth, db, groups, http_api, metrics, ws_handler

CLIENT = Path(__file__).resolve().parent.parent / "client"

db.init_db()                       # create tables on a fresh clone

app = FastAPI()
app.include_router(ws_handler.router)
app.include_router(auth.router)    # /register and /login
app.include_router(groups.router)   # /users and /groups
app.include_router(http_api.router)  # /api/send and /api/poll
app.include_router(metrics.router)   # /metrics and /dashboard
app.add_middleware(metrics.TrafficCounter)   # counts bytes sent on /ws and /api for /metrics
app.mount("/js", StaticFiles(directory=CLIENT / "js"), name="js")


@app.get("/")
def index():
    return FileResponse(CLIENT / "index.html")


# Start with:  python -m server.main   (from the repo root)
if __name__ == "__main__":
    import uvicorn
    # 0.0.0.0 = listen on every network interface, so phones on the Wi-Fi can reach the laptop.
    # Ping every 3 s and drop the socket if no pong within 3 s: a phone that vanishes (airplane
    # mode, dead battery) sends no close frame, and uvicorn's default (20 s + 20 s) would keep it
    # "active" for ~40 s. With 3 + 3 it is removed in about 6 s.
    uvicorn.run(app, host="0.0.0.0", port=8000, ws_ping_interval=3, ws_ping_timeout=3)
