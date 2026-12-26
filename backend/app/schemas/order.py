import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.domain.vocabulary import OrderStatus


class PreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_total: int | None = Field(default=None, gt=0)


class PlaceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirmation_id: str = Field(min_length=1, max_length=64)


class OrderLine(BaseModel):
    dish_id: str
    name: str
    unit_price: int
    quantity: int


class PreviewResponse(BaseModel):
    confirmation_id: str
    expires_at: datetime
    restaurant_name: str
    items: list[OrderLine]
    total: int
    address: str
    eta_minutes: int
    warnings: list[str]


class OrderEventResponse(BaseModel):
    status: OrderStatus
    at: datetime


class OrderResponse(BaseModel):
    order_id: uuid.UUID
    status: OrderStatus
    items: list[OrderLine]
    total: int
    address: str
    eta_minutes: int
    placed_at: datetime
    timeline: list[OrderEventResponse]
