from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import JwtSettings, access_token_user_id, get_jwt_settings
from app.database import get_db
from app.exceptions import ForbiddenError, UnauthorizedError
from app.models import User
from app.models.enums import UserRole
from app.services.user_service import get_user_by_session_token


Database = Annotated[Session, Depends(get_db)]
TokenSettings = Annotated[JwtSettings, Depends(get_jwt_settings)]
bearer = HTTPBearer(auto_error=False, bearerFormat="JWT")
BearerCredentials = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
ROLE_LEVEL = {"user": 0, "manager": 1, "admin": 2}


def get_current_user(db: Database, credentials: BearerCredentials, settings: TokenSettings) -> User:
    if credentials:
        token = credentials.credentials
        user_id = access_token_user_id(token, settings)
        if user_id is not None:
            user = get_user_by_session_token(db, token, user_id)
            if user is not None:
                return user
    raise UnauthorizedError()


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_role(role: UserRole):
    def check(user: CurrentUser) -> User:
        if ROLE_LEVEL[user.role] < ROLE_LEVEL[role]:
            message = "Administrator required" if role == "admin" else "Manager role required"
            raise ForbiddenError(message)
        return user
    return check


Manager = Annotated[User, Depends(require_role("manager"))]
Administrator = Annotated[User, Depends(require_role("admin"))]
