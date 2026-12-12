import os
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from hashlib import pbkdf2_hmac, sha256
from hmac import compare_digest
from uuid import uuid4

import bcrypt
import jwt

from app.schemas.common import MAX_BIGINT


JWT_ISSUER = "task-tracker"
JWT_AUDIENCE = "task-tracker-api"
JWT_ALGORITHM = "HS256"
BCRYPT_SCHEME = "bcrypt_sha256$"


def _password_digest(password: str) -> bytes:
    # A fixed-length ASCII input preserves UTF-8 passwords beyond bcrypt's 72-byte limit.
    return sha256(password.encode("utf-8")).hexdigest().encode("ascii")


def hash_password(password: str) -> str:
    return BCRYPT_SCHEME + bcrypt.hashpw(_password_digest(password), bcrypt.gensalt(rounds=12)).decode("ascii")


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        if stored_hash.startswith(BCRYPT_SCHEME):
            return bcrypt.checkpw(_password_digest(password), stored_hash[len(BCRYPT_SCHEME):].encode("ascii"))
        if stored_hash.startswith(("$2a$", "$2b$", "$2y$")):
            return bcrypt.checkpw(password.encode("utf-8"), stored_hash.encode("ascii"))
        scheme, rounds, salt, expected = stored_hash.split("$")
        if scheme == "pbkdf2_sha256" and rounds == "600000":
            digest = pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), 600_000)
            return compare_digest(digest.hex(), expected)
    except ValueError:
        pass
    return False


@dataclass(frozen=True)
class JwtSettings:
    secret: str = field(repr=False)
    expire_minutes: int = 30


def get_jwt_settings() -> JwtSettings:
    secret = os.getenv("JWT_SECRET_KEY", "")
    if len(secret.encode("utf-8")) < 32 or secret == "replace_with_a_random_secret_at_least_32_bytes":
        raise RuntimeError("Set JWT_SECRET_KEY to a random secret of at least 32 bytes.")
    try:
        minutes = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))
    except ValueError:
        minutes = 0
    if not 1 <= minutes <= 60:
        raise RuntimeError("ACCESS_TOKEN_EXPIRE_MINUTES must be between 1 and 60.")
    return JwtSettings(secret, minutes)


def create_access_token(user_id: int, settings: JwtSettings) -> tuple[str, datetime]:
    now = datetime.now(UTC).replace(microsecond=0)
    expires = now + timedelta(minutes=settings.expire_minutes)
    token = jwt.encode({
        "sub": str(user_id), "iss": JWT_ISSUER, "aud": JWT_AUDIENCE,
        "iat": now, "exp": expires, "jti": uuid4().hex,
    }, settings.secret, algorithm=JWT_ALGORITHM)
    return token, expires


def access_token_user_id(token: str, settings: JwtSettings) -> int | None:
    try:
        claims = jwt.decode(
            token, settings.secret, algorithms=[JWT_ALGORITHM],
            issuer=JWT_ISSUER, audience=JWT_AUDIENCE,
            options={"require": ["sub", "iss", "aud", "iat", "exp", "jti"]},
        )
        user_id = int(claims["sub"])
    except (jwt.InvalidTokenError, ValueError, TypeError):
        return None
    return user_id if 0 < user_id <= MAX_BIGINT else None
