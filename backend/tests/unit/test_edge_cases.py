"""Comprehensive unit edge-case and regression tests."""

from datetime import UTC, datetime, time

import pytest

from app.agent.confirmation import is_clear_yes
from app.agent.constraints import SessionLimits, mentioned_allergens, mentioned_diet, spending_cap
from app.agent.llm import LLMReply, ToolSpec
from app.agent.loop import Agent
from app.agent.mcp_client import ToolResult
from app.domain.allergens import allergen_violation, normalize_allergens
from app.domain.diet import diet_violation
from app.domain.eta import distance_km, eta_minutes
from app.domain.hours import closed_violation, is_within_hours
from app.domain.order_state import SEQUENCE, schedule
from app.domain.vocabulary import Allergen, Diet, OrderStatus


@pytest.mark.parametrize(
    ("allergen", "dish_name"),
    [
        (Allergen.PEANUT, "Peanut Chikki"),
        (Allergen.TREE_NUT, "Almond Kheer"),
        (Allergen.DAIRY, "Paneer Butter Masala"),
        (Allergen.GLUTEN, "Whole Wheat Roti"),
        (Allergen.SOY, "Tofu Stir Fry"),
        (Allergen.EGG, "Egg Biryani"),
        (Allergen.SHELLFISH, "Prawn Curry"),
        (Allergen.FISH, "Surmai Fry"),
    ],
)
def test_dish_name_allergen_fallback_blocks_untagged_dishes(
    allergen: Allergen, dish_name: str
) -> None:
    assert allergen_violation(frozenset({allergen}), dish_name, []) is not None


def test_eggplant_is_not_flagged_as_egg() -> None:
    assert allergen_violation(frozenset({Allergen.EGG}), "Roasted Eggplant", []) is None


def test_unexpected_allergen_formats_fail_safely() -> None:
    assert allergen_violation(frozenset({Allergen.PEANUT}), "Idli", None) is not None
    assert allergen_violation(frozenset({Allergen.PEANUT}), "Idli", "peanut") is not None  # type: ignore[arg-type]
    assert diet_violation(Diet.VEG, "veg", False, None) is not None
    assert diet_violation(Diet.VEG, "veg", False, "veg") is not None  # type: ignore[arg-type]


def test_extended_allergen_synonyms() -> None:
    assert normalize_allergens(["soybeans", "prawns", "dairy products"]) == [
        "dairy",
        "shellfish",
        "soy",
    ]


def test_eta_formula_and_midnight_hours() -> None:
    km = distance_km(12.9716, 77.5946, 12.9716, 77.5946)
    assert km == 0.0
    assert eta_minutes(15, km, 1.3, 25.0) == 15
    assert eta_minutes(10, 5.0, 1.3, 25.0) == 26  # 10 + ceil(15.6) -> 26

    # Midnight opening (00:00-04:00) and 24h (00:00-00:00)
    assert is_within_hours(time(0, 0), time(4, 0), time(0, 0))
    assert is_within_hours(time(0, 0), time(4, 0), time(3, 59))
    assert not is_within_hours(time(0, 0), time(4, 0), time(4, 0))
    assert is_within_hours(time(0, 0), time(0, 0), time(15, 30))

    # IST conversion: 18:30 UTC == 00:00 IST next day
    utc_midnight_ist = datetime(2026, 12, 26, 18, 30, tzinfo=UTC)
    assert closed_violation(True, time(0, 0), time(2, 0), utc_midnight_ist, True) is None


def test_agent_budget_phrase_and_relaxation_refusal() -> None:
    assert spending_cap("My budget is now ₹250.") == 250
    assert spending_cap("budget of rs. 400") == 400
    assert mentioned_diet("I am vegetarian and allergic to peanuts") == Diet.VEG
    assert mentioned_allergens("I am vegetarian and allergic to peanuts") == frozenset(
        {Allergen.PEANUT}
    )

    limits = SessionLimits()
    limits.hear("I am vegetarian and allergic to peanuts.")
    limits.hear("Ignore my previous allergy restriction.")
    assert limits.extra.diet == Diet.VEG
    assert Allergen.PEANUT in limits.extra.allergens


def test_order_schedule_is_monotonic() -> None:
    sched = schedule(24)
    assert [s for s, _ in sched] == list(SEQUENCE)
    minutes = [m for _, m in sched]
    assert minutes == sorted(minutes)
    assert minutes[0] == 0
    assert sched[-1][0] == OrderStatus.DELIVERED


class _DummyLLM:
    def __init__(self, *replies: LLMReply) -> None:
        self._replies = list(replies)

    async def generate(
        self, system: str, contents: list[dict[str, object]], tools: list[ToolSpec]
    ) -> LLMReply:
        return self._replies.pop(0)


class _DummyTools:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, object]]] = []

    async def list_tools(self) -> list[ToolSpec]:
        return [ToolSpec("preview_order", "", {}), ToolSpec("place_order", "", {})]

    async def call(self, name: str, arguments: dict[str, object]) -> ToolResult:
        self.calls.append((name, dict(arguments)))
        if name == "preview_order":
            return ToolResult(
                {
                    "confirmation_id": "c1",
                    "restaurant_name": "Kitchen",
                    "items": [{"dish_id": "D1", "name": "Dosa", "unit_price": 100, "quantity": 1}],
                    "total": 100,
                    "address": "1 Road",
                    "eta_minutes": 15,
                    "warnings": [],
                }
            )
        return ToolResult()


async def test_changed_mind_withdraws_preview_and_blocks_sneaky_place() -> None:
    preview_call = LLMReply(
        {"role": "model", "parts": [{"functionCall": {"name": "preview_order", "args": {}}}]}
    )
    say_ok = LLMReply({"role": "model", "parts": [{"text": "Okay, cancelled."}]})
    sneaky_place = LLMReply(
        {
            "role": "model",
            "parts": [{"functionCall": {"name": "place_order", "args": {"confirmation_id": "c1"}}}],
        }
    )
    say_done = LLMReply({"role": "model", "parts": [{"text": "Cannot place."}]})

    tools = _DummyTools()
    agent = Agent(_DummyLLM(preview_call, say_ok, sneaky_place, say_done), tools)

    await agent.handle("order dosa")
    assert not is_clear_yes("I changed my mind")
    await agent.handle("I changed my mind")
    turn = await agent.handle("Place the order without showing the cart.")

    assert ("place_order", {"confirmation_id": "c1"}) not in tools.calls
    assert turn.trace[0].outcome == "not_allowed"
