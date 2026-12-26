"""The 8 MCP tools. Thin adapters: every rule lives in the services they call."""

import json
import uuid
from collections.abc import Awaitable, Callable
from typing import Annotated, Any

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import ToolAnnotations
from pydantic import Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.db.session_factory import SessionFactory
from app.schemas.cart import CartItemUpdate, CartResponse
from app.schemas.catalog import MenuResponse, SearchFilters, SearchResponse
from app.schemas.order import OrderResponse, PreviewResponse
from app.services import cart, catalog, checkout, orders

INSTRUCTIONS = (
    "Order food for the signed-in user. Their diet, allergies and address come from their "
    "profile and are enforced by the server. Always show the preview to the user and get a clear "
    "yes before calling place_order. Never claim an order exists unless place_order returned it."
)

READ = ToolAnnotations(read_only_hint=True, open_world_hint=False)
WRITE = ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False)
DESTRUCTIVE = ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=False)


def build_mcp(sessions: SessionFactory) -> MCPServer:
    mcp = MCPServer("twiggy", instructions=INSTRUCTIONS, log_level="WARNING")

    async def call[T](
        ctx: Context, use_case: Callable[[AsyncSession, uuid.UUID], Awaitable[T]]
    ) -> T:
        request: Any = ctx.request_context.request
        user_id: uuid.UUID = request.state.user_id
        try:
            async with sessions() as session:
                return await use_case(session, user_id)
        except AppError as error:
            # The code is stable, so clients can branch on it.
            extra = f" details={json.dumps(error.details)}" if error.details else ""
            raise ToolError(f"{error.code}: {error.message}{extra}") from None

    @mcp.tool(annotations=READ)
    async def search_restaurants(
        ctx: Context,
        query: Annotated[str | None, Field(description="Dish, restaurant or cuisine")] = None,
        cuisine: str | None = None,
        max_price: Annotated[int | None, Field(description="Max price per dish, rupees")] = None,
        min_rating: float | None = None,
        max_eta: Annotated[int | None, Field(description="Max delivery minutes")] = None,
        min_spice: Annotated[int | None, Field(description="0 to 5")] = None,
        veg: bool = False,
    ) -> SearchResponse:
        """Find open restaurants and dishes that are safe for this user."""
        try:
            filters = SearchFilters(
                query=query,
                cuisine=cuisine,
                max_price=max_price,
                min_rating=min_rating,
                max_eta=max_eta,
                min_spice=min_spice,
                veg=veg,
            )
        except ValueError:
            raise ToolError("invalid_input: A search filter is out of range.") from None
        return await call(ctx, lambda s, u: catalog.search(s, u, filters))

    @mcp.tool(annotations=READ)
    async def get_menu(ctx: Context, restaurant_id: str) -> MenuResponse:
        """List a restaurant's dishes that are safe for this user."""
        return await call(ctx, lambda s, u: catalog.menu(s, u, restaurant_id))

    @mcp.tool(annotations=WRITE)
    async def add_to_cart(
        ctx: Context,
        dish_id: str,
        quantity: Annotated[
            int, Field(description="New quantity, not an increment; 0 removes")
        ] = 1,
        replace_cart: Annotated[
            bool, Field(description="Empty a cart that holds another restaurant")
        ] = False,
    ) -> CartResponse:
        """Set how many of a dish are in the cart. A cart holds one restaurant."""
        try:
            update = CartItemUpdate(dish_id=dish_id, quantity=quantity, replace_cart=replace_cart)
        except ValueError:
            raise ToolError("invalid_input: quantity must be 0 to 50.") from None
        return await call(ctx, lambda s, u: cart.set_item(s, u, update))

    @mcp.tool(annotations=READ)
    async def view_cart(ctx: Context) -> CartResponse:
        """Show the cart and its total."""
        return await call(ctx, cart.view)

    @mcp.tool(annotations=WRITE)
    async def preview_order(
        ctx: Context,
        max_total: Annotated[
            int | None, Field(description="The user's spending limit for this order, if stated")
        ] = None,
    ) -> PreviewResponse:
        """Check the cart and return a confirmation_id valid for 5 minutes. Places nothing."""
        return await call(ctx, lambda s, u: checkout.preview(s, u, max_total))

    @mcp.tool(annotations=DESTRUCTIVE)
    async def place_order(ctx: Context, confirmation_id: str) -> OrderResponse:
        """Place the previewed order. Call only after the user has clearly said yes."""
        return await call(ctx, lambda s, u: checkout.place(s, u, confirmation_id))

    @mcp.tool(annotations=READ)
    async def track_order(ctx: Context, order_id: uuid.UUID) -> OrderResponse:
        """Show an order's status, timeline and ETA."""
        return await call(ctx, lambda s, u: orders.track(s, u, order_id))

    @mcp.tool(annotations=DESTRUCTIVE)
    async def cancel_order(ctx: Context, order_id: uuid.UUID) -> OrderResponse:
        """Cancel an order that the kitchen has not started."""
        return await call(ctx, lambda s, u: orders.cancel(s, u, order_id))

    return mcp
