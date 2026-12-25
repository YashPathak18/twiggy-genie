from fastapi import APIRouter

from app.api.deps import CurrentAuth, SessionDep
from app.schemas.cart import CartItemUpdate, CartResponse
from app.services import cart

router = APIRouter(prefix="/api/cart", tags=["cart"])


@router.get("")
async def view_cart(current: CurrentAuth, session: SessionDep) -> CartResponse:
    return await cart.view(session, current.user_id)


@router.put("/items")
async def set_item(body: CartItemUpdate, current: CurrentAuth, session: SessionDep) -> CartResponse:
    return await cart.set_item(session, current.user_id, body)
