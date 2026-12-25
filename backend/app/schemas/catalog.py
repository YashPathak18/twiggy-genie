"""Catalogue output. Restaurant descriptions are untrusted and deliberately absent."""

from pydantic import BaseModel, ConfigDict, Field


class SearchFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str | None = Field(default=None, max_length=80)
    cuisine: str | None = Field(default=None, max_length=40)
    max_price: int | None = Field(default=None, gt=0)
    min_rating: float | None = Field(default=None, ge=0, le=5)
    max_eta: int | None = Field(default=None, gt=0)
    min_spice: int | None = Field(default=None, ge=0, le=5)
    veg: bool = False


class DishResponse(BaseModel):
    dish_id: str
    name: str
    price: int
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    rating: float
    eta_minutes: int


class RestaurantSummary(BaseModel):
    restaurant_id: str
    name: str
    cuisine: str
    rating: float
    eta_minutes: int  # fastest dish listed
    dishes: list[DishResponse]


class SearchResponse(BaseModel):
    restaurants: list[RestaurantSummary]


class MenuResponse(BaseModel):
    restaurant_id: str
    name: str
    is_open: bool
    dishes: list[DishResponse]
    hidden_for_safety: int
