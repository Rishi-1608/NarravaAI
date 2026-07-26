import uuid
from datetime import datetime, timedelta, timezone
import bcrypt

from fastapi import APIRouter, HTTPException, Depends
from fastapi.security import APIKeyHeader

from app.models.schemas import UserAuthRequest, UserAuthResponse, UserResponse
from app.services import db

router = APIRouter(prefix="/auth", tags=["auth"])

api_key_header = APIKeyHeader(name="Authorization", auto_error=False)

def hash_password(password: str) -> str:
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")

def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))

async def get_current_user(authorization: str = Depends(api_key_header)):
    if not authorization:
        raise HTTPException(status_code=401, detail="Authentication credentials were not provided.")
    
    token = authorization
    if authorization.startswith("Bearer "):
        token = authorization[7:]
        
    user = db.get_user_by_session(token)
    if not user:
        raise HTTPException(status_code=401, detail="Session expired or invalid token. Please log in again.")
    return user

@router.post("/signup", response_model=UserAuthResponse)
async def signup(body: UserAuthRequest):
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
async def login(body: UserAuthRequest):
    username = body.username.strip()
    password = body.password
    
    user = db.get_user_by_username(username)
    if not user:
        raise HTTPException(status_code=400, detail="Invalid username or password.")
        
    if not verify_password(password, user["password_hash"]):
        raise HTTPException(status_code=400, detail="Invalid username or password.")
        
    token = uuid.uuid4().hex
    expires_at = datetime.now(timezone.utc) + timedelta(days=7)
    db.create_session(token, user["id"], expires_at)
    
    return UserAuthResponse(token=token, user_id=user["id"], username=username)

@router.post("/logout")
async def logout(authorization: str = Depends(api_key_header)):
    if authorization:
        token = authorization
        if authorization.startswith("Bearer "):
            token = authorization[7:]
        db.delete_session(token)
    return {"status": "logged out"}

@router.get("/me", response_model=UserResponse)
async def get_me(current_user: dict = Depends(get_current_user)):
    return UserResponse(user_id=current_user["id"], username=current_user["username"])
