import uuid
from datetime import datetime, timedelta, timezone
import bcrypt

from fastapi import APIRouter, HTTPException, Depends, Request
from fastapi.security import APIKeyHeader

from app.core.config import settings
from app.routers._limits import enforce
from app.services import limits

from app.models.schemas import UserAuthRequest, UserAuthResponse, UserResponse
from app.services import db

router = APIRouter(prefix="/auth", tags=["auth"])

api_key_header = APIKeyHeader(name="Authorization", auto_error=False)

def hash_password(password: str) -> str:
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")

def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))

def get_current_user(authorization: str = Depends(api_key_header)):
    if not authorization:
        raise HTTPException(status_code=401, detail="Authentication credentials were not provided.")

    token = authorization
    if authorization.startswith("Bearer "):
        token = authorization[7:]

    user = db.get_user_by_session(token)
    if not user:
        raise HTTPException(status_code=401, detail="Session expired or invalid token. Please log in again.")
    return user

LOGIN_WINDOW_S = 600


def _client_ip(request: Request) -> str:
    # Render and Vercel put the caller first in X-Forwarded-For.
    fwd = request.headers.get("x-forwarded-for", "")
    return fwd.split(",")[0].strip() or (request.client.host if request.client else "?")


@router.post("/signup", response_model=UserAuthResponse)
def signup(body: UserAuthRequest, request: Request):
    enforce(f"signup:{_client_ip(request)}", 5, 3600, "sign-ups")
    username = body.username.strip()
    password = body.password

    if len(username) < 3:
        raise HTTPException(status_code=400, detail="Username must be at least 3 characters long.")
    if len(password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters long.")

    existing = db.get_user_by_username(username)
    if existing:
        raise HTTPException(status_code=400, detail="Username is already taken.")

    password_hash = hash_password(password)
    user_id = db.create_user(username, password_hash)
    if not user_id:
        raise HTTPException(status_code=500, detail="Could not create user. Please try again.")

    token = uuid.uuid4().hex
    expires_at = datetime.now(timezone.utc) + timedelta(days=7)
    db.create_session(token, user_id, expires_at)

    return UserAuthResponse(token=token, user_id=user_id, username=username)

@router.post("/login", response_model=UserAuthResponse)
def login(body: UserAuthRequest, request: Request):
    username = body.username.strip()
    password = body.password
    key = f"login:{username.lower()}:{_client_ip(request)}"
    wait = limits.peek(key, settings.LOGIN_FAILURES, LOGIN_WINDOW_S)
    if wait is not None:
        raise HTTPException(status_code=429, detail=f"Too many wrong passwords. Try again in {int(wait // 60) + 1} minutes.")

    user = db.get_user_by_username(username)
    if not user or not verify_password(password, user["password_hash"]):
        limits.hit(key, settings.LOGIN_FAILURES, LOGIN_WINDOW_S)
        raise HTTPException(status_code=400, detail="Invalid username or password.")
    limits.clear(key)

    token = uuid.uuid4().hex
    expires_at = datetime.now(timezone.utc) + timedelta(days=7)
    db.create_session(token, user["id"], expires_at)
    try:
        db.prune_sessions(user["id"])
    except Exception:
        pass

    return UserAuthResponse(token=token, user_id=user["id"], username=username)

@router.post("/logout")
def logout(authorization: str = Depends(api_key_header)):
    if authorization:
        token = authorization
        if authorization.startswith("Bearer "):
            token = authorization[7:]
        db.delete_session(token)
    return {"status": "logged out"}

@router.get("/me", response_model=UserResponse)
def get_me(current_user: dict = Depends(get_current_user)):
    return UserResponse(user_id=current_user["id"], username=current_user["username"])
