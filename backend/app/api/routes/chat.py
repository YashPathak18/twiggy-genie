from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field

from app.agent.llm import LLM, GeminiLLM, LLMError
from app.api.deps import CurrentAuth, limit_auth
from app.core.config import get_settings
from app.core.errors import AppError

router = APIRouter(prefix="/api/chat", tags=["chat"])


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1, max_length=500)


class Step(BaseModel):
    tool: str
    outcome: str


class ChatResponse(BaseModel):
    reply: str
    trace: list[Step]


def get_llm() -> LLM:
    settings = get_settings()
    if settings.gemini_api_key is None:
        raise AppError("chat_unavailable", "Chat is not configured.", 503)
    return GeminiLLM(settings.gemini_api_key.get_secret_value(), settings.gemini_model)


@router.post("", dependencies=[Depends(limit_auth)])
async def chat(
    body: ChatRequest,
    request: Request,
    current: CurrentAuth,
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(HTTPBearer())],
    llm: Annotated[LLM, Depends(get_llm)],
) -> ChatResponse:
    try:
        turn = await request.app.state.chats.send(
            current.user_id, credentials.credentials, body.message, llm, get_settings().mcp_url
        )
    except LLMError:
        raise AppError("model_unavailable", "The model is busy. Try again.", 502) from None
    return ChatResponse(
        reply=turn.reply, trace=[Step(tool=s.tool, outcome=s.outcome) for s in turn.trace]
    )
