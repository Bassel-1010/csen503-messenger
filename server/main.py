# server/main.py - app entry point (D will extend this)
from fastapi import FastAPI
from server import ws_handler

app = FastAPI()
app.include_router(ws_handler.router)