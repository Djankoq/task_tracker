from secrets import token_urlsafe

from fastapi import APIRouter, Response, status
from sqlalchemy import select
from sqlalchemy.orm import undefer

from app.core.dependencies import BearerCredentials, CurrentUser, Database, TokenSettings
from app.core.security import BCRYPT_SCHEME, create_access_token, hash_password, verify_password
from app.exceptions import UnauthorizedError
from app.models import AuthSession, User
from app.schemas.auth import AccessToken, LoginRequest, RegisterRequest
from app.schemas.user import UserRead
from app.services.crud import CRUD_ERRORS, write_transaction
from app.services.user_service import revoke_sessions, session_token_hash


router = APIRouter(prefix="/auth", tags=["auth"])
DUMMY_HASH = hash_password(token_urlsafe(32))


@router.post(
    "/register", status_code=status.HTTP_201_CREATED,
    responses={code: CRUD_ERRORS[code] for code in (400, 409)},
)
def register(payload: RegisterRequest, db: Database) -> UserRead:
    with write_transaction(db):
        user = User(
            login=payload.login, display_name=payload.display_name,
            password_hash=hash_password(payload.password.get_secret_value()),
        )
        db.add(user)
        db.flush()
        profile = UserRead.model_validate(user)
    return profile


@router.post("/login", responses={code: CRUD_ERRORS[code] for code in (400, 401)})
def login(payload: LoginRequest, response: Response, db: Database, settings: TokenSettings) -> AccessToken:
    password = payload.password.get_secret_value()
    with write_transaction(db):
        user = db.scalar(
            select(User).where(User.login == payload.login.strip().lower())
            .options(undefer(User.password_hash)).with_for_update()
        )
        stored_hash = user.password_hash if user else DUMMY_HASH
        valid = verify_password(password, stored_hash)
        if user is None or not user.is_active or not valid:
            raise UnauthorizedError("Incorrect login or password")
        if not stored_hash.startswith(BCRYPT_SCHEME):
            user.password_hash = hash_password(password)
        token, expires_at = create_access_token(user.user_id, settings)
        db.add(AuthSession(user_id=user.user_id, token_hash=session_token_hash(token), expires_at=expires_at))
    response.headers["Cache-Control"] = "no-store"
    return AccessToken(access_token=token, expires_in=settings.expire_minutes * 60)


@router.get("/me", responses={401: CRUD_ERRORS[401]})
def me(user: CurrentUser) -> UserRead:
    return UserRead.model_validate(user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, responses={401: CRUD_ERRORS[401]})
def logout(db: Database, user: CurrentUser, credentials: BearerCredentials) -> Response:
    if credentials is None:
        raise UnauthorizedError()
    with write_transaction(db):
        revoke_sessions(db, user.user_id, credentials.credentials)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
