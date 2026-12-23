from fastapi import APIRouter, Depends, Response, status

from app.api.deps import CurrentAuth, SessionDep, limit_auth
from app.schemas.auth import (
    LoginRequest,
    RegisterRequest,
    RegisterResponse,
    TokenResponse,
    UserResponse,
)
from app.services import auth

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", status_code=status.HTTP_201_CREATED, dependencies=[Depends(limit_auth)])
async def register(
    body: RegisterRequest, session: SessionDep, response: Response
) -> RegisterResponse:
    user, token = await auth.register(session, body.email, body.password.get_secret_value())
    response.headers["Cache-Control"] = "no-store"
    return RegisterResponse(
        user=UserResponse.model_validate(user),
        access_token=token.value,
        expires_at=token.expires_at,
    )


@router.post("/login", dependencies=[Depends(limit_auth)])
async def login(body: LoginRequest, session: SessionDep, response: Response) -> TokenResponse:
    token = await auth.login(session, body.email, body.password.get_secret_value())
    response.headers["Cache-Control"] = "no-store"
    return TokenResponse(access_token=token.value, expires_at=token.expires_at)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(current: CurrentAuth, session: SessionDep) -> None:
    await auth.logout(session, current)


@router.get("/me")
async def me(current: CurrentAuth, session: SessionDep) -> UserResponse:
    return UserResponse.model_validate(await auth.get_user(session, current.user_id))
