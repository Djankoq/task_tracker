from hashlib import sha256

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models import AuthSession, User


def session_token_hash(token: str) -> bytes:
    return sha256(token.encode("utf-8")).digest()


def get_user_by_session_token(db: Session, token: str, user_id: int) -> User | None:
    statement = (
        select(User)
        .join(User.auth_sessions)
        .where(
            User.user_id == user_id,
            User.is_active.is_(True),
            AuthSession.token_hash == session_token_hash(token),
            AuthSession.expires_at > func.statement_timestamp(),
            AuthSession.revoked_at.is_(None),
        )
    )
    return db.scalar(statement)


def revoke_sessions(db: Session, user_id: int, token: str | None = None) -> None:
    statement = update(AuthSession).where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
    if token is not None:
        statement = statement.where(AuthSession.token_hash == session_token_hash(token))
    db.execute(statement.values(revoked_at=func.clock_timestamp()))
