from pydantic import BaseModel, ConfigDict, Field


class CartItemUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dish_id: str = Field(min_length=1, max_length=8)
    quantity: int = Field(ge=0, le=50)  # the new quantity; 0 removes the dish
    replace_cart: bool = False


class CartLine(BaseModel):
    dish_id: str
    name: str
    unit_price: int
    quantity: int
    line_total: int
    problem: str | None  # set when the dish is no longer safe or available


class CartResponse(BaseModel):
    restaurant_id: str | None
    restaurant_name: str | None
    items: list[CartLine]
    total: int
    eta_minutes: int | None
