from datetime import datetime, timedelta, timezone
from typing import Any

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from passlib.context import CryptContext

from backend.config import get_settings
from backend.database import get_database

settings = get_settings()
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
bearer_scheme = HTTPBearer(auto_error=False)

ALGORITHM = getattr(settings, "jwt_algorithm", "HS256")
SECRET_KEY = getattr(settings, "jwt_secret", None) or getattr(settings, "secret_key", "change-me-in-env")
ACCESS_TOKEN_EXPIRE_MINUTES = int(getattr(settings, "access_token_expire_minutes", 60 * 24))


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(user_id: str, email: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "user_id": str(user_id),
        "email": email,
        "exp": expire,
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )

    token = credentials.credentials
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        ) from exc

    raw_user_id = payload.get("user_id") or payload.get("sub")
    email = payload.get("email")
    db = get_database()

    user_doc = None
    if raw_user_id:
        try:
            user_doc = db["users"].find_one({"_id": ObjectId(str(raw_user_id))})
        except (InvalidId, TypeError):
            user_doc = None

    if not user_doc and email:
        user_doc = db["users"].find_one({"email": str(email).strip().lower()})

    if not user_doc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    user_doc["id"] = str(user_doc["_id"])
    return user_doc