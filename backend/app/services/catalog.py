"""Search and menus. Unsafe dishes are dropped here, before any client sees them."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utc_now
from app.core.config import get_settings
from app.core.errors import AppError
from app.db.models import Dish, Profile, Restaurant
from app.db.repositories import dishes, restaurants
from app.domain.eta import distance_km, eta_minutes
from app.domain.hours import closed_violation
from app.domain.restrictions import Restrictions
from app.domain.violations import Violation
from app.domain.vocabulary import VegType
from app.schemas.catalog import (
    DishResponse,
    MenuResponse,
    RestaurantSummary,
    SearchFilters,
    SearchResponse,
)
from app.services.profile import require_profile

MAX_RESTAURANTS = 10
MAX_DISHES_PER_RESTAURANT = 5


def closed_problem(restaurant: Restaurant) -> Violation | None:
    return closed_violation(
        restaurant.is_open,
        restaurant.opens_at,
        restaurant.closes_at,
        utc_now(),
        get_settings().enforce_opening_hours,
    )


def delivery_eta(profile: Profile, restaurant: Restaurant, prep_minutes: int) -> int:
    settings = get_settings()
    km = distance_km(restaurant.lat, restaurant.lng, profile.lat, profile.lng)
    return eta_minutes(prep_minutes, km, settings.eta_road_factor, settings.eta_speed_kmh)


def _to_response(profile: Profile, restaurant: Restaurant, dish: Dish) -> DishResponse:
    return DishResponse(
        dish_id=dish.id,
        name=dish.name,
        price=dish.price,
        veg_type=dish.veg_type,
        jain_friendly=dish.jain_friendly,
        spice_level=dish.spice_level,
        allergens=dish.allergens,
        rating=float(dish.rating),
        eta_minutes=delivery_eta(profile, restaurant, dish.prep_minutes),
    )


def _singularize(word: str) -> str:
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def _matches(filters: SearchFilters, restaurant: Restaurant, dish: Dish) -> bool:
    if filters.max_price is not None and dish.price > filters.max_price:
        return False
    if filters.min_spice is not None and dish.spice_level < filters.min_spice:
        return False
    if filters.veg and dish.veg_type != VegType.VEG:
        return False
    if filters.query:
        text = f"{dish.name} {restaurant.name} {restaurant.cuisine}".lower()
        tokens = filters.query.strip().lower().split()
        return all(t in text or _singularize(t) in text for t in tokens)
    return True


async def search(
    session: AsyncSession, user_id: uuid.UUID, filters: SearchFilters
) -> SearchResponse:
    profile = await require_profile(session, user_id)
    restrictions = Restrictions.parse(profile.diet, profile.allergens)
    rows = await dishes.in_city(session, profile.city, filters.cuisine, filters.min_rating)

    found: dict[str, tuple[Restaurant, list[DishResponse]]] = {}
    for restaurant, dish in rows:
        if closed_problem(restaurant) or restrictions.violations(dish):
            continue
        if not _matches(filters, restaurant, dish):
            continue
        response = _to_response(profile, restaurant, dish)
        if filters.max_eta is not None and response.eta_minutes > filters.max_eta:
            continue
        found.setdefault(restaurant.id, (restaurant, []))[1].append(response)

    summaries = [
        RestaurantSummary(
            restaurant_id=restaurant.id,
            name=restaurant.name,
            cuisine=restaurant.cuisine,
            rating=float(restaurant.rating),
            eta_minutes=min(d.eta_minutes for d in matched),
            dishes=sorted(matched, key=lambda d: (-d.rating, d.price))[:MAX_DISHES_PER_RESTAURANT],
        )
        for restaurant, matched in found.values()
    ]
    summaries.sort(key=lambda s: (-s.rating, s.eta_minutes, s.restaurant_id))
    return SearchResponse(restaurants=summaries[:MAX_RESTAURANTS])


async def menu(session: AsyncSession, user_id: uuid.UUID, restaurant_id: str) -> MenuResponse:
    profile = await require_profile(session, user_id)
    restaurant = await restaurants.get(session, restaurant_id)
    if restaurant is None or restaurant.city != profile.city:
        raise AppError("not_found", "Restaurant not found in your city.", 404)
    restrictions = Restrictions.parse(profile.diet, profile.allergens)
    everything = await dishes.for_restaurant(session, restaurant.id)
    safe = [dish for dish in everything if not restrictions.violations(dish)]
    return MenuResponse(
        restaurant_id=restaurant.id,
        name=restaurant.name,
        is_open=closed_problem(restaurant) is None,
        dishes=[_to_response(profile, restaurant, dish) for dish in safe],
        hidden_for_safety=len(everything) - len(safe),
    )
