"""One Genie conversation per user, kept in memory (lost on restart, single instance only)."""

import asyncio
import uuid
from typing import Any

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from app.agent.llm import LLM, ToolSpec
from app.agent.loop import Agent, Turn
from app.agent.mcp_client import McpToolClient, ToolClient, ToolResult

MAX_SESSIONS = 500


class _Tools:
    """The agent outlives a request; its MCP connection does not."""

    current: ToolClient

    async def list_tools(self) -> list[ToolSpec]:
        return await self.current.list_tools()

    async def call(self, name: str, arguments: dict[str, Any]) -> ToolResult:
        return await self.current.call(name, arguments)


class ChatSessions:
    def __init__(self) -> None:
        self._sessions: dict[uuid.UUID, tuple[Agent, _Tools, asyncio.Lock]] = {}

    async def send(self, user_id: uuid.UUID, token: str, text: str, llm: LLM, mcp_url: str) -> Turn:
        if user_id not in self._sessions:
            if len(self._sessions) >= MAX_SESSIONS:
                self._sessions.pop(next(iter(self._sessions)))
            tools = _Tools()
            self._sessions[user_id] = (Agent(llm, tools), tools, asyncio.Lock())
        agent, tools, lock = self._sessions[user_id]
        async with lock:  # two tabs must not interleave one conversation
            headers = {"Authorization": f"Bearer {token}"}
            async with httpx2.AsyncClient(headers=headers, timeout=60) as http:
                async with Client(streamable_http_client(mcp_url, http_client=http)) as mcp:
                    tools.current = McpToolClient(mcp)
                    return await agent.handle(text)
