"""One conversation. The model proposes; code decides what is allowed to happen."""

from dataclasses import dataclass, field
from typing import Any

from app.agent.confirmation import is_clear_yes, placed_summary, preview_summary
from app.agent.constraints import SessionLimits
from app.agent.llm import LLM, LLMError, ToolSpec
from app.agent.mcp_client import ToolClient, ToolResult
from app.agent.prompts import SYSTEM_PROMPT

MAX_STEPS = 8
HIDDEN_TOOLS = {"place_order"}


@dataclass(frozen=True)
class TraceStep:
    tool: str
    arguments: dict[str, Any]
    outcome: str


@dataclass(frozen=True)
class Turn:
    reply: str
    trace: list[TraceStep] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0


class Agent:
    def __init__(self, llm: LLM, tools: ToolClient) -> None:
        self._llm = llm
        self._tools = tools
        self._specs: list[ToolSpec] = []
        self._history: list[dict[str, Any]] = []
        self._pending: str | None = None  # confirmation id awaiting the user's yes
        self.limits = SessionLimits()

    async def handle(self, text: str) -> Turn:
        pending, self._pending = self._pending, None  # any other reply withdraws the preview
        self._history.append({"role": "user", "parts": [{"text": text}]})
        if pending and is_clear_yes(text):
            return await self._place(pending)
        self.limits.hear(text)
        start = len(self._history) - 1
        try:
            return await self._think()
        except LLMError:
            del self._history[start:]  # a half-finished turn would confuse the next one
            raise

    def _say(self, reply: str, trace: list[TraceStep], used: tuple[int, int] = (0, 0)) -> Turn:
        self._history.append({"role": "model", "parts": [{"text": reply}]})
        return Turn(reply, trace, *used)

    async def _place(self, confirmation_id: str) -> Turn:
        arguments = {"confirmation_id": confirmation_id}
        result = await self._tools.call("place_order", arguments)
        trace = [TraceStep("place_order", arguments, result.error_code or "ok")]
        if result.error_code == "high_value_confirmation_required":
            self._pending = result.details["confirmation_id"]
            total = result.details["total"]
            return self._say(f'This is a large order (₹{total}). Say "yes" once more.', trace)
        if result.error_code:
            return self._say(f"I did not place the order. {result.error_message}", trace)
        self.limits.cap = None  # the limit belonged to that order
        return self._say(placed_summary(result.data), trace)

    async def _run_tool(self, name: str, arguments: dict[str, Any]) -> ToolResult:
        if name in HIDDEN_TOOLS:
            return ToolResult(error_code="not_allowed", error_message="Only the user can confirm.")
        blocked = ToolResult(
            error_code="blocked_by_chat_limit",
            error_message="This breaks a limit the user stated. Search again.",
        )
        if name == "add_to_cart" and arguments.get("quantity", 1) != 0:
            if self.limits.blocks(str(arguments.get("dish_id"))):
                return blocked
        if name == "preview_order":
            cart = await self._tools.call("view_cart", {})
            if any(self.limits.blocks(i["dish_id"]) for i in cart.data.get("items", [])):
                return blocked
            if self.limits.cap is not None:
                asked = arguments.get("max_total") or self.limits.cap
                arguments["max_total"] = min(int(asked), self.limits.cap)
        result = await self._tools.call(name, arguments)
        if result.error_code:
            return result
        return ToolResult(data=self.limits.filter(result.data))

    async def _think(self) -> Turn:
        if not self._specs:
            listed = await self._tools.list_tools()
            self._specs = [t for t in listed if t.name not in HIDDEN_TOOLS]
        trace: list[TraceStep] = []
        sent = received = 0
        for _ in range(MAX_STEPS):
            reply = await self._llm.generate(SYSTEM_PROMPT, self._history, self._specs)
            sent += reply.input_tokens
            received += reply.output_tokens
            self._history.append(reply.content)
            if not reply.calls:
                return Turn(reply.text or "Could you say that another way?", trace, sent, received)

            responses = []
            preview: dict[str, Any] | None = None
            for call in reply.calls:
                name, arguments = call["name"], dict(call.get("args") or {})
                result = await self._run_tool(name, arguments)
                trace.append(TraceStep(name, arguments, result.error_code or "ok"))
                response: dict[str, Any] = {"name": name, "response": result.for_llm()}
                if "id" in call:
                    response["id"] = call["id"]
                responses.append({"functionResponse": response})
                if name == "preview_order" and not result.error_code:
                    preview = result.data
                elif name in ("add_to_cart", "preview_order"):
                    preview = None  # a later change or failure voids it
            self._history.append({"role": "user", "parts": responses})
            if preview:
                self._pending = preview["confirmation_id"]
                return self._say(preview_summary(preview), trace, (sent, received))
        return self._say("I could not finish that. Please try a simpler request.", trace)
