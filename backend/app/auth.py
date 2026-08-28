from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Cookie, HTTPException, status
from pwdlib import PasswordHash

from core.config import get_settings

settings = get_settings()
password_hash = PasswordHash.recommended()
COOKIE_NAME = "sunostreamer_session"


def make_token(email: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": email, "iat": now, "exp": now + timedelta(hours=settings.jwt_ttl_hours)}
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


async def require_owner(sunostreamer_session: str | None = Cookie(default=None)) -> str:
    if not sunostreamer_session:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Требуется вход")
    try:
        payload = jwt.decode(sunostreamer_session, settings.jwt_secret, algorithms=["HS256"])
        return str(payload["sub"])
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Сессия истекла") from exc
