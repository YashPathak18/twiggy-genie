import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, field_validator


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr

    @field_validator("email")
    @classmethod
    def lower_case(cls, value: str) -> str:
        return value.lower()


class RegisterRequest(Credentials):
    password: SecretStr = Field(min_length=8, max_length=128)


class LoginRequest(Credentials):
    # No minimum beyond 1: login must not reveal the password policy through validation.
    password: SecretStr = Field(min_length=1, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str | None  # eval users have no email


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105
    expires_at: datetime


class RegisterResponse(TokenResponse):
    user: UserResponse
