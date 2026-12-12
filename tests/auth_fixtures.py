from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe
from uuid import uuid4

import jwt

from app.core.security import JWT_ALGORITHM, JWT_AUDIENCE, JWT_ISSUER, JwtSettings
from app.services.user_service import session_token_hash


SETTINGS = JwtSettings(token_urlsafe(48))
SEED_PASSWORD = "TaskTrackerDemo2026!"


def signed_token(user_id: int, *, expired: bool = False, audience: str = JWT_AUDIENCE) -> str:
    now = datetime.now(UTC)
    return jwt.encode({
        "sub": str(user_id), "aud": audience, "iss": JWT_ISSUER,
        "iat": now - timedelta(hours=1), "jti": uuid4().hex,
        "exp": now + timedelta(minutes=-1 if expired else 60),
    }, SETTINGS.secret, algorithm=JWT_ALGORITHM)


def auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


TOKENS = {login: signed_token(user_id) for login, user_id in {"admin": 1, "olga": 2, "anna": 3, "ivan": 4}.items()}
TOKEN_HASHES = [(login, session_token_hash(token)) for login, token in TOKENS.items()]
ADMIN = auth_header(TOKENS["admin"])
MANAGER = auth_header(TOKENS["olga"])
EXECUTOR = auth_header(TOKENS["anna"])
REGULAR = auth_header(TOKENS["ivan"])
