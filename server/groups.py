"""
groups.py - group chat management endpoints (Person B).

All routes require a valid token (Authorization: Bearer <token>); the
logged-in user is found by auth.current_user. Sending messages TO a group is
handled by A's real-time handler and D's HTTP API, which call
db.get_group_members(group_id) to know who should receive each message.
"""
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from server import db
from server.auth import current_user

router = APIRouter()


class GroupIn(BaseModel):
    """JSON body for POST /groups."""
    name: str
    members: List[str]          # usernames; the creator is added automatically


@router.post("/groups")
def create_group(body: GroupIn, user: str = Depends(current_user)):
    name = body.name.strip()
    if not name:
        raise HTTPException(400, "Group name required")

    # Reject usernames that don't exist, so the group has no ghost members.
    known = set(db.list_users())
    unknown = [m for m in body.members if m not in known]
    if unknown:
        raise HTTPException(400, f"Unknown users: {', '.join(unknown)}")

    members = set(body.members) | {user}
    if len(members) < 2:
        raise HTTPException(400, "A group needs at least 2 members")

    gid = db.create_group(name, user, list(members))
    return {"id": gid, "name": name, "members": sorted(members)}


@router.get("/groups")
def my_groups(user: str = Depends(current_user)):
    """Groups the logged-in user belongs to, each with its member list."""
    result = []
    for g in db.get_user_groups(user):
        result.append({"id": g["id"], "name": g["name"],
                       "members": db.get_group_members(g["id"])})
    return result


@router.get("/users")
def all_users(user: str = Depends(current_user)):
    """Everyone except the caller (used for the chat list and group form)."""
    return [u for u in db.list_users() if u != user]
