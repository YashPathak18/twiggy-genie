"""The agent reaches the shop only through MCP, like any other client."""

import json
import re
from dataclasses import dataclass, field
from typing import Any, Protocol

from mcp import Client

from app.agent.llm import ToolSpec

_ERROR = re.compile(r"(?:Error executing tool \w+: )?(\w+): (.*?)(?: details=(\{.*\}))?$", re.S)


@dataclass(frozen=True)
class ToolResult:
    data: dict[str, Any] = field(default_factory=dict)
    error_code: str | None = None
    error_message: str = ""
    details: dict[str, Any] = field(default_factory=dict)

    def for_llm(self) -> dict[str, Any]:
        if self.error_code:
            return {"error": {"code": self.error_code, "message": self.error_message}}
        return {"output": self.data}


class ToolClient(Protocol):
    async def list_tools(self) -> list[ToolSpec]: ...

    async def call(self, name: str, arguments: dict[str, Any]) -> ToolResult: ...


def parse_error(text: str) -> ToolResult:
    match = _ERROR.match(text)
    if not match:
        return ToolResult(error_code="tool_failed", error_message=text)
    details = json.loads(match[3]) if match[3] else {}
    return ToolResult(error_code=match[1], error_message=match[2], details=details)


class McpToolClient:
    def __init__(self, client: Client) -> None:
        self._client = client

    async def list_tools(self) -> list[ToolSpec]:
        listed = await self._client.list_tools()
        return [ToolSpec(t.name, t.description or "", t.input_schema) for t in listed.tools]

    async def call(self, name: str, arguments: dict[str, Any]) -> ToolResult:
        result = await self._client.call_tool(name, arguments)
        if result.is_error:
            text = " ".join(getattr(block, "text", "") for block in result.content)
            return parse_error(text)
        return ToolResult(data=result.structured_content or {})
