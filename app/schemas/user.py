from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator

from app.models.enums import UserRole
from app.schemas.common import DatabaseText, NonBlankText, RecordId


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: RecordId
    login: DatabaseText
    display_name: NonBlankText
    is_admin: bool
    role: UserRole
    is_active: bool

    @field_validator("login")
    @classmethod
    def valid_login(cls, value: str) -> str:
        if not value or value != value.strip().lower():
            raise ValueError("Login must be nonempty, lowercase and without surrounding whitespace")
        return value


class UserIdentity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    login: DatabaseText
    display_name: NonBlankText

    @field_validator("login")
    @classmethod
    def valid_login(cls, value: str) -> str:
        return UserRead.valid_login(value)


class UserWrite(UserIdentity):
    role: UserRole | None = None
    is_active: bool | None = None
    is_admin: bool | None = None

    @model_validator(mode="after")
    def validate_role_fields(self):
        if self.role is not None and self.is_admin is not None and self.is_admin != (self.role == "admin"):
            raise ValueError("role and is_admin must agree")
        return self

    def assigned_role(self) -> UserRole | None:
        if self.role is not None or self.is_admin is None:
            return self.role
        return "admin" if self.is_admin else "user"


class UserCreate(UserWrite):
    password: SecretStr = Field(min_length=8, max_length=128)


class UserUpdate(UserWrite):
    # Omit password to keep the current hash; it is never returned to clients.
    password: SecretStr | None = Field(default=None, min_length=8, max_length=128)
