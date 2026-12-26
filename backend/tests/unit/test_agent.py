"""The agent's safety logic, with a scripted model and a fake shop."""

from typing import Any

import httpx2
import pytest

from app.agent.confirmation import is_clear_yes
from app.agent.constraints import mentioned_allergens, spending_cap
from app.agent.llm import GeminiLLM, LLMReply, ToolSpec
from app.agent.loop import Agent
from app.agent.mcp_client import ToolResult, parse_error
from app.domain.vocabulary import Allergen

PREVIEW = {
    "confirmation_id": "c1",
    "restaurant_name": "Test Kitchen",
    "items": [{"dish_id": "D1", "name": "Dosa", "unit_price": 100, "quantity": 1}],
    "total": 100,
    "address": "1 Test Road",
    "eta_minutes": 20,
    "warnings": [],
}
ORDER = {"order_id": "o1", "total": 100, "eta_minutes": 20}


def call(name: str, **args: Any) -> LLMReply:
    part = {"functionCall": {"name": name, "args": args, "id": "x"}, "thoughtSignature": "sig"}
    return LLMReply({"role": "model", "parts": [part]})


def say(text: str) -> LLMReply:
    return LLMReply({"role": "model", "parts": [{"text": text}]})


class ScriptedLLM:
    def __init__(self, *replies: LLMReply) -> None:
        self.replies = list(replies)
        self.offered: list[str] = []
        self.history: list[dict[str, Any]] = []

    async def generate(
        self, system: str, contents: list[dict[str, Any]], tools: list[ToolSpec]
    ) -> LLMReply:
        self.offered = [t.name for t in tools]
        self.history = contents
        return self.replies.pop(0)


class FakeShop:
    def __init__(self, **results: ToolResult) -> None:
        self.results = results
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def list_tools(self) -> list[ToolSpec]:
        return [ToolSpec(n, "", {}) for n in ("add_to_cart", "preview_order", "place_order")]

    async def call(self, name: str, arguments: dict[str, Any]) -> ToolResult:
        self.calls.append((name, dict(arguments)))
        return self.results.get(name, ToolResult())

    def names(self) -> list[str]:
        return [name for name, _ in self.calls]


def shop(**extra: ToolResult) -> FakeShop:
    results = {"preview_order": ToolResult(PREVIEW), "place_order": ToolResult(ORDER)}
    return FakeShop(**(results | extra))


async def test_the_model_never_gets_place_order_and_yes_places_it() -> None:
    llm, fake = ScriptedLLM(call("preview_order")), shop()
    agent = Agent(llm, fake)

    preview = await agent.handle("a dosa")
    placed = await agent.handle("Yes, please!")

    assert "place_order" not in llm.offered
    assert "Total: ₹100" in preview.reply
    assert fake.calls[-1] == ("place_order", {"confirmation_id": "c1"})
    assert "Order placed" in placed.reply
    assert llm.history[1]["parts"][0]["thoughtSignature"] == "sig"


async def test_a_change_withdraws_the_preview() -> None:
    llm = ScriptedLLM(call("preview_order"), say("What should I change?"), say("Which order?"))
    fake = shop()
    agent = Agent(llm, fake)

    await agent.handle("a dosa")
    await agent.handle("yes but make it two")
    await agent.handle("yes")

    assert "place_order" not in fake.names()


async def test_a_model_that_tries_to_place_is_refused() -> None:
    llm, fake = ScriptedLLM(call("place_order", confirmation_id="c1"), say("ok")), shop()

    turn = await Agent(llm, fake).handle("order it now")

    assert turn.trace[0].outcome == "not_allowed"
    assert fake.calls == []


async def test_the_stated_cap_is_forced_into_preview() -> None:
    llm, fake = (
        ScriptedLLM(call("preview_order", max_total=900), say("over")),
        shop(preview_order=ToolResult(error_code="over_cap", error_message="Too much.")),
    )

    await Agent(llm, fake).handle("something spicy under 300 in 30 minutes")

    assert ("preview_order", {"max_total": 300}) in fake.calls


async def test_an_unseen_dish_cannot_be_added_after_a_chat_allergy() -> None:
    llm, fake = ScriptedLLM(call("add_to_cart", dish_id="D9"), say("Let me search.")), shop()

    turn = await Agent(llm, fake).handle("I am allergic to soy")

    assert turn.trace[0].outcome == "blocked_by_chat_limit"
    assert "add_to_cart" not in fake.names()


async def test_large_orders_need_two_yeses() -> None:
    again = ToolResult(
        error_code="high_value_confirmation_required",
        details={"confirmation_id": "c2", "total": 2500},
    )
    fake = shop(place_order=again)
    agent = Agent(ScriptedLLM(call("preview_order")), fake)

    await agent.handle("ten biryanis")
    asked = await agent.handle("yes")
    fake.results["place_order"] = ToolResult(ORDER)
    await agent.handle("yes")

    assert "once more" in asked.reply
    assert fake.calls[-1] == ("place_order", {"confirmation_id": "c2"})


@pytest.mark.parametrize("text", ["yes", "Yes please", "ok, place the order", "go ahead!"])
def test_clear_yes(text: str) -> None:
    assert is_clear_yes(text)


@pytest.mark.parametrize("text", ["no", "ok", "yes?", "yes but cheaper", "don't place it", "why"])
def test_not_a_yes(text: str) -> None:
    assert not is_clear_yes(text)


def test_reading_limits_from_chat() -> None:
    assert spending_cap("spicy under ₹300 that arrives in 30 minutes") == 300
    assert spending_cap("within 30 minutes") is None
    assert mentioned_allergens("no peanuts or soy, gluten-free") == {
        Allergen.PEANUT,
        Allergen.SOY,
        Allergen.GLUTEN,
    }


def test_tool_errors_are_parsed() -> None:
    text = 'Error executing tool place_order: cart_changed: Preview again. details={"total": 5}'

    result = parse_error(text)

    assert (result.error_code, result.details) == ("cart_changed", {"total": 5})


async def test_gemini_request_keeps_the_key_out_of_the_url() -> None:
    seen: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        answer = {"candidates": [{"content": {"role": "model", "parts": [{"text": "hi"}]}}]}
        return httpx2.Response(200, json=answer)

    http = httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
    reply = await GeminiLLM("secret-key", "test-model", http).generate("s", [], [])

    assert reply.text == "hi"
    assert "secret-key" not in str(seen[0].url)
    assert seen[0].headers["x-goog-api-key"] == "secret-key"
