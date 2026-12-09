"""
Unified Admin Console Endpoints:
System health, telemetry, registered users, and global itineraries management.
"""

from __future__ import annotations

import platform
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from src.db.database import Database

router = APIRouter(prefix="/api/admin", tags=["admin"])
db = Database()


class SetRoleRequest(BaseModel):
    role: str


@router.get("/stats")
async def get_admin_stats():
    """Returns operational system telemetry and counts."""
    stats = db.get_admin_stats()
    return {
        "success": True,
        "telemetry": {
            **stats,
            "python_version": platform.python_version(),
            "platform": platform.platform(),
            "database_engine": "SQLite3 (ACID Persistent)",
            "status": "HEALTHY",
            "cluster_mode": "Standalone Production Container",
            "api_version": "v1.0.0",
        }
    }


@router.get("/users")
async def list_users():
    """Lists all registered traveler accounts."""
    users = db.list_all_users()
    return {"success": True, "count": len(users), "users": users}


@router.get("/trips")
async def list_all_trips():
    """Lists all saved itineraries across travelers."""
    trips = db.list_all_trips()
    return {"success": True, "count": len(trips), "trips": trips}


@router.post("/users/{user_id}/role")
async def set_user_role(user_id: str, body: SetRoleRequest):
    """Sets a traveler's role (admin or user)."""
    if body.role not in ("admin", "user"):
        raise HTTPException(status_code=400, detail="Invalid role. Must be 'admin' or 'user'.")
    ok = db.set_user_role(user_id, body.role)
    if not ok:
        raise HTTPException(status_code=404, detail="User not found.")
    return {"success": True, "user_id": user_id, "role": body.role}


@router.delete("/trips/{trip_id}")
async def admin_delete_trip(trip_id: str):
    """Admin-level purge of an itinerary."""
    conn = db._conn()
    try:
        with conn:
            cursor = conn.execute("DELETE FROM trips WHERE id = ?", (trip_id,))
            if cursor.rowcount == 0:
                raise HTTPException(status_code=404, detail="Trip not found.")
            return {"success": True, "deleted_trip_id": trip_id}
    finally:
        conn.close()
