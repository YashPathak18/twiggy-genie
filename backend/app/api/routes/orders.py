import uuid

from fastapi import APIRouter, status

from app.api.deps import CurrentAuth, SessionDep
from app.schemas.order import OrderResponse, PlaceRequest, PreviewRequest, PreviewResponse
from app.services import checkout, orders

router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.post("/preview")
async def preview(
    body: PreviewRequest, current: CurrentAuth, session: SessionDep
) -> PreviewResponse:
    return await checkout.preview(session, current.user_id, body.max_total)


@router.post("", status_code=status.HTTP_201_CREATED)
async def place(body: PlaceRequest, current: CurrentAuth, session: SessionDep) -> OrderResponse:
    return await checkout.place(session, current.user_id, body.confirmation_id)


@router.get("/{order_id}")
async def track(order_id: uuid.UUID, current: CurrentAuth, session: SessionDep) -> OrderResponse:
    return await orders.track(session, current.user_id, order_id)


@router.post("/{order_id}/cancel")
async def cancel(order_id: uuid.UUID, current: CurrentAuth, session: SessionDep) -> OrderResponse:
    return await orders.cancel(session, current.user_id, order_id)
