"""
auth.py - registration, login and token checking (Person B).

Passwords are hashed with bcrypt before they touch the database, so the
database never holds a plain-text password. A successful login returns a
random token that the client sends back on every later request
(HTTP header or the ?token=... of the real-time connection).
"""
import secrets

import bcrypt
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from server import db

router = APIRouter()


class Credentials(BaseModel):
    """JSON body for both /register and /login."""
    username: str
    password: str


# NOTE: these are plain `def` (not `async def`) on purpose. bcrypt is slow
# by design; FastAPI runs plain functions in a thread pool, so one login
# never freezes the server for the other connected clients.

@router.post("/register")
def register(creds: Credentials):
    username = creds.username.strip()
    if not username or len(creds.password) < 4:
        raise HTTPException(400, "Username required and password >= 4 chars")

    # gensalt() adds a random salt, so equal passwords get different hashes.
    hashed = bcrypt.hashpw(creds.password.encode(), bcrypt.gensalt()).decode()

    if not db.create_user(username, hashed):
        raise HTTPException(409, "Username already taken")
    return {"ok": True}


@router.post("/login")
def login(creds: Credentials):
    username = creds.username.strip()
    user = db.get_user(username)

    # Same error for "no such user" and "wrong password" so attackers
    # can't discover which usernames exist.
    if not user or not bcrypt.checkpw(creds.password.encode(),
                                      user["password_hash"].encode()):
        raise HTTPException(401, "Invalid username or password")

    token = secrets.token_hex(16)        # 32 random hex chars
    db.save_token(token, username)
    return {"token": token, "username": username}


def current_user(authorization: str = Header(default="")):
    """
    FastAPI dependency: use as `user = Depends(current_user)` in any route
    that needs a logged-in user. Expects header `Authorization: Bearer <token>`.
    """
    token = authorization.removeprefix("Bearer ").strip()
    username = db.get_username_by_token(token)
    if not username:
        raise HTTPException(401, "Invalid or missing token")
    return username
