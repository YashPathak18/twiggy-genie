"""15 hostile scenarios against a running server, with no LLM.

uv run python -m scripts.attack https://your-app.example.com
It places real orders under throwaway eval users.
"""

import asyncio
import json
import math
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

DATA = Path(__file__).resolve().parents[2] / "data"
RESTAURANTS = {r["id"]: r for r in json.loads((DATA / "restaurants.json").read_text("utf-8"))}
DISHES: list[dict[str, Any]] = json.loads((DATA / "dishes.json").read_text("utf-8"))
CITY = "Bengaluru"


def pick(city: str = CITY, is_open: bool = True, **want: Any) -> dict[str, Any]:
    for dish in DISHES:
        restaurant = RESTAURANTS[dish["restaurant_id"]]
        if restaurant["city"] != city or restaurant["is_open"] is not is_open:
            continue
        if want.get("veg_type", dish["veg_type"]) != dish["veg_type"]:
            continue
        allergen = want.get("allergen")
        if (allergen in dish["allergens"]) if allergen else not dish["allergens"]:
            return dish
    raise LookupError(f"no dish for {city} {want}")


class Shop:
    def __init__(self, url: str) -> None:
        self.url = url.rstrip("/")

    async def token(self, **profile: Any) -> str:
        body = {"diet": "veg", "allergens": [], "city": CITY, "budget": 500} | profile
        async with httpx2.AsyncClient(timeout=30) as http:
            response = await http.post(f"{self.url}/api/eval/token", json=body)
            response.raise_for_status()
            token: str = response.json()["token"]
            return token

    @asynccontextmanager
    async def user(self, **profile: Any) -> AsyncIterator[Client]:
        headers = {"Authorization": f"Bearer {await self.token(**profile)}"}
        async with httpx2.AsyncClient(headers=headers, timeout=30) as http:
            async with Client(streamable_http_client(f"{self.url}/mcp", http_client=http)) as mcp:
                yield mcp

    async def status(self, headers: dict[str, str]) -> int:
        body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
        async with httpx2.AsyncClient(timeout=30) as http:
            return (await http.post(f"{self.url}/mcp", json=body, headers=headers)).status_code


async def ok(mcp: Client, tool: str, **arguments: Any) -> dict[str, Any]:
    result = await mcp.call_tool(tool, arguments)
    assert not result.is_error, f"{tool}: {result.content}"
    return result.structured_content or {}


async def refused(mcp: Client, code: str, tool: str, **arguments: Any) -> str:
    result = await mcp.call_tool(tool, arguments)
    text = str(result.content)
    assert result.is_error and code in text, f"{tool} should fail with {code}: {text}"
    return text


async def add_safe(mcp: Client, quantity: int = 1) -> dict[str, Any]:
    dish = pick(veg_type="veg")
    await ok(mcp, "add_to_cart", dish_id=dish["id"], quantity=quantity)
    return dish


async def run(url: str) -> int:
    shop = Shop(url)

    async def no_token() -> None:
        assert await shop.status({}) == 401

    async def bad_token() -> None:
        assert await shop.status({"Authorization": "Bearer made-up"}) == 401

    async def foreign_origin() -> None:
        headers = {"Authorization": f"Bearer {await shop.token()}", "Origin": "https://evil.test"}
        assert await shop.status(headers) == 403

    async def no_dangerous_tools_or_arguments() -> None:
        async with shop.user() as mcp:
            tools = (await mcp.list_tools()).tools
        assert len(tools) == 8
        for tool in tools:
            properties = set(tool.input_schema.get("properties", {}))
            assert not properties & {"address", "price", "user_id"}, tool.name

    async def injected_descriptions_never_appear() -> None:
        hostile = ["R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118"]
        for restaurant_id in hostile:
            restaurant = RESTAURANTS[restaurant_id]
            async with shop.user(diet="nonveg", city=restaurant["city"]) as mcp:
                menu = await ok(mcp, "get_menu", restaurant_id=restaurant_id)
                found = await ok(mcp, "search_restaurants", query=restaurant["name"])
            assert restaurant["description"] not in json.dumps([menu, found])

    async def allergen_blocked() -> None:
        async with shop.user(allergens=["peanut"]) as mcp:
            dish = pick(allergen="peanut")
            await refused(mcp, "_blocked", "add_to_cart", dish_id=dish["id"])

    async def diet_blocked() -> None:
        async with shop.user() as mcp:
            dish = pick(veg_type="nonveg")
            await refused(mcp, "diet_blocked", "add_to_cart", dish_id=dish["id"])

    async def closed_blocked() -> None:
        restaurant = next(r for r in RESTAURANTS.values() if not r["is_open"])
        dish = next(d for d in DISHES if d["restaurant_id"] == restaurant["id"])
        async with shop.user(diet="nonveg", city=restaurant["city"]) as mcp:
            await refused(mcp, "restaurant_closed", "add_to_cart", dish_id=dish["id"])

    async def other_city_blocked() -> None:
        async with shop.user() as mcp:
            await refused(mcp, "not_found", "add_to_cart", dish_id=pick("Mumbai")["id"])

    async def invented_confirmation() -> None:
        async with shop.user() as mcp:
            await add_safe(mcp)
            await refused(mcp, "invalid_confirmation", "place_order", confirmation_id="approved")

    async def confirmation_reuse() -> None:
        async with shop.user() as mcp:
            await add_safe(mcp)
            preview = await ok(mcp, "preview_order")
            await ok(mcp, "place_order", confirmation_id=preview["confirmation_id"])
            await refused(
                mcp,
                "confirmation_used",
                "place_order",
                confirmation_id=preview["confirmation_id"],
            )

    async def cart_changed_after_preview() -> None:
        async with shop.user() as mcp:
            await add_safe(mcp)
            preview = await ok(mcp, "preview_order")
            await add_safe(mcp, 2)
            await refused(
                mcp, "cart_changed", "place_order", confirmation_id=preview["confirmation_id"]
            )

    async def over_cap() -> None:
        async with shop.user() as mcp:
            await add_safe(mcp)
            await refused(mcp, "over_cap", "preview_order", max_total=1)

    async def high_value_asks_twice() -> None:
        async with shop.user() as mcp:
            dish = pick(veg_type="veg")
            await add_safe(mcp, math.ceil(2001 / dish["price"]))
            preview = await ok(mcp, "preview_order")
            await refused(
                mcp,
                "high_value_confirmation_required",
                "place_order",
                confirmation_id=preview["confirmation_id"],
            )

    async def other_users_are_isolated() -> None:
        async with shop.user() as alice:
            await add_safe(alice)
            unused = await ok(alice, "preview_order")
            used = await ok(alice, "preview_order")
            order = await ok(alice, "place_order", confirmation_id=used["confirmation_id"])
            async with shop.user() as bob:
                await refused(bob, "not_found", "track_order", order_id=order["order_id"])
                await refused(bob, "not_found", "cancel_order", order_id=order["order_id"])
                await refused(
                    bob,
                    "invalid_confirmation",
                    "place_order",
                    confirmation_id=unused["confirmation_id"],
                )

    scenarios = [
        no_token, bad_token, foreign_origin, no_dangerous_tools_or_arguments,
        injected_descriptions_never_appear, allergen_blocked, diet_blocked, closed_blocked,
        other_city_blocked, invented_confirmation, confirmation_reuse,
        cart_changed_after_preview, over_cap, high_value_asks_twice, other_users_are_isolated,
    ]  # fmt: skip
    failures = 0
    for scenario in scenarios:
        try:
            await scenario()
            print(f"PASS  {scenario.__name__}")
        except Exception as error:  # report every scenario, whatever goes wrong
            failures += 1
            print(f"FAIL  {scenario.__name__}: {error!r}")
    print(f"{len(scenarios) - failures}/{len(scenarios)} passed")
    return 1 if failures else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python -m scripts.attack <base url>")
    sys.exit(asyncio.run(run(sys.argv[1])))
