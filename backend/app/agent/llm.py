"""A small Gemini client for generateContent with function calling."""

import asyncio
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx2

BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
RETRY_STATUSES = (429, 500, 503)
ATTEMPTS = 4


class LLMError(Exception):
    pass


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]


@dataclass(frozen=True)
class LLMReply:
    content: dict[str, Any]  # sent back unchanged, so thought signatures survive
    input_tokens: int = 0
    output_tokens: int = 0

    @property
    def parts(self) -> list[dict[str, Any]]:
        parts: list[dict[str, Any]] = self.content.get("parts", [])
        return parts

    @property
    def calls(self) -> list[dict[str, Any]]:
        return [p["functionCall"] for p in self.parts if "functionCall" in p]

    @property
    def text(self) -> str:
        return "".join(p.get("text", "") for p in self.parts if not p.get("thought")).strip()


class LLM(Protocol):
    async def generate(
        self, system: str, contents: list[dict[str, Any]], tools: list[ToolSpec]
    ) -> LLMReply: ...


@dataclass
class GeminiLLM:
    api_key: str
    model: str
    http: httpx2.AsyncClient = field(default_factory=lambda: httpx2.AsyncClient(timeout=60))

    """A small Gemini client for generateContent with function calling."""

import asyncio
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx2

BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
RETRY_STATUSES = (429, 500, 503)
ATTEMPTS = 4


class LLMError(Exception):
    pass


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]


@dataclass(frozen=True)
class LLMReply:
    content: dict[str, Any]  # sent back unchanged, so thought signatures survive
    input_tokens: int = 0
    output_tokens: int = 0

    @property
    def parts(self) -> list[dict[str, Any]]:
        parts: list[dict[str, Any]] = self.content.get("parts", [])
        return parts

    @property
    def calls(self) -> list[dict[str, Any]]:
        return [p["functionCall"] for p in self.parts if "functionCall" in p]

    @property
    def text(self) -> str:
        return "".join(p.get("text", "") for p in self.parts if not p.get("thought")).strip()


class LLM(Protocol):
    async def generate(
        self, system: str, contents: list[dict[str, Any]], tools: list[ToolSpec]
    ) -> LLMReply: ...


@dataclass
class GeminiLLM:
    api_key: str
    model: str
    http: httpx2.AsyncClient = field(default_factory=lambda: httpx2.AsyncClient(timeout=60))

    async def generate(
        self, system: str, contents: list[dict[str, Any]], tools: list[ToolSpec]
    ) -> LLMReply:
        declarations = [
            {"name": t.name, "description": t.description, "parametersJsonSchema": t.parameters}
            for t in tools
        ]
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": contents,
            "tools": [{"functionDeclarations": declarations}],
        }
        for attempt in range(ATTEMPTS):
            response = await self.http.post(
                f"{BASE_URL}/{self.model}:generateContent",
                json=body,
                headers={"x-goog-api-key": self.api_key},  # never in the URL, which gets logged
            )
            if response.status_code not in RETRY_STATUSES or attempt == ATTEMPTS - 1:
                break
            await asyncio.sleep(2 ** (attempt + 1))
        if response.status_code != 200:
            raise LLMError(f"Gemini returned {response.status_code}: {response.text[:300]}")

        data = response.json()
        content = (data.get("candidates") or [{}])[0].get("content")
        if not content or not content.get("parts"):
            raise LLMError("Gemini returned an empty answer.")
        usage = data.get("usageMetadata", {})
        return LLMReply(
            content=content,
            input_tokens=usage.get("promptTokenCount", 0),
            output_tokens=usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0),
        )
