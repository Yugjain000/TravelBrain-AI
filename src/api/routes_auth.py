"""
Authentication endpoints: Registration, Login, Current User, Logout.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, field_validator

from src.api.auth import (
    AUTH_COOKIE_NAME,
    create_access_token,
    get_current_user_optional,
    get_current_user_required,
)
from src.db.database import Database

router = APIRouter(prefix="/api/auth", tags=["auth"])
db = Database()


class RegisterRequest(BaseModel):
    email: str
    password: str
    name: str

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        v = v.strip().lower()
        if "@" not in v or "." not in v.split("@")[-1]:
            raise ValueError("Invalid email format")
        return v


class LoginRequest(BaseModel):
    email: str
    password: str


@router.post("/register")
async def register(body: RegisterRequest, response: Response):
    try:
        user = db.create_user(body.email, body.password, body.name)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    token = create_access_token({"sub": user["id"], "email": user["email"]})
    response.set_cookie(
        key=AUTH_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        max_age=60 * 60 * 24 * 7,
    )
    return {"success": True, "user": user, "token": token}


@router.post("/login")
async def login(body: LoginRequest, response: Response):
    user = db.authenticate_user(body.email, body.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
        )

    token = create_access_token({"sub": user["id"], "email": user["email"]})
    response.set_cookie(
        key=AUTH_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        max_age=60 * 60 * 24 * 7,
    )
    return {"success": True, "user": user, "token": token}


@router.get("/me")
async def get_me(user: dict = Depends(get_current_user_required)):
    return {"success": True, "user": user}


class UpdateProfileRequest(BaseModel):
    name: str | None = None
    home_city: str | None = None
    currency: str | None = None
    travel_pace: str | None = None


@router.put("/profile")
async def update_profile(body: UpdateProfileRequest, user: dict = Depends(get_current_user_required)):
    updated = db.update_user_profile(
        user["id"],
        name=body.name,
        home_city=body.home_city,
        currency=body.currency,
        travel_pace=body.travel_pace,
    )
    return {"success": True, "user": updated}


@router.post("/logout")
async def logout(response: Response):
    response.delete_cookie(AUTH_COOKIE_NAME)
    return {"success": True, "message": "Logged out successfully."}
