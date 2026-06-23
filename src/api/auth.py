"""Admin-only JWT auth."""
import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone
from typing import Callable

from dotenv import load_dotenv
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt

from wlh_agent.config import load_settings
from wlh_agent.db.sqlite_store import SQLiteStore

load_dotenv()

SECRET_KEY = os.getenv("JWT_SECRET_KEY", "wlh-super-secret-jwt-key")
ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "480"))

ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "wlh2024")

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


def _store() -> SQLiteStore:
    return SQLiteStore(load_settings().database_file)


def hash_password(plain: str) -> str:
    return hashlib.sha256(plain.encode()).hexdigest()


def verify_password(plain: str, hashed: str) -> bool:
    return hmac.compare_digest(hash_password(plain), hashed)


def seed_users() -> None:
    """Seed admin user from environment on startup."""
    store = _store()
    store.initialize()

    if not store.user_exists(ADMIN_USERNAME):
        store.create_user(
            username=ADMIN_USERNAME,
            password_hash=hash_password(ADMIN_PASSWORD),
            role="admin",
            team_name="",
        )


def authenticate_user(username: str, password: str) -> dict | None:
    user = _store().get_user_by_username(username)
    if not user:
        return None
    if not verify_password(password, user["password_hash"]):
        return None
    return user


def create_access_token(user: dict) -> str:
    payload = {
        "sub": user["username"],
        "role": user["role"],
        "user_id": user["id"],
        "exp": datetime.now(timezone.utc) + timedelta(minutes=EXPIRE_MINUTES),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def get_current_user(token: str = Depends(oauth2_scheme)) -> dict:
    credentials_exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub", "")
        role: str = payload.get("role", "")
        user_id: int = payload.get("user_id", 0)
        if not username or not role:
            raise credentials_exc
    except JWTError:
        raise credentials_exc
    return {
        "username": username,
        "role": role,
        "user_id": user_id,
    }


def require_role(*roles: str) -> Callable:
    def dependency(current_user: dict = Depends(get_current_user)) -> dict:
        if current_user["role"] not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Requires role: {', '.join(roles)}",
            )
        return current_user

    return dependency


require_admin = require_role("admin")
