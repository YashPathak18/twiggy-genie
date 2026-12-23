"""Create a throwaway user with a profile for automated tests. It gets no other powers."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.db.models import Profile, User
from app.db.repositories import profiles, restaurants, users
from app.domain.allergens import UnknownAllergenError, normalize_allergens
from app.domain.locations import city_key
from app.domain.vocabulary import Allergen, Diet
from app.services import auth


async def create_eval_user(
    session: AsyncSession, diet: Diet, allergens: list[str], city: str, budget: int | None
) -> str:
    try:
        known_allergens = normalize_allergens(allergens)
    except UnknownAllergenError:
        supported = ", ".join(a.value for a in Allergen)
        raise AppError("unknown_allergen", f"Supported allergens: {supported}.", 422) from None

    centre = await restaurants.find_city_centre(session, city_key(city))
    if centre is None:
        raise AppError("unknown_city", "We do not deliver in this city.", 422)
    city_name, lat, lng = centre

    user = User(is_eval=True)
    await users.add(session, user)
    profiles.add(
        session,
        Profile(
            user_id=user.id,
            address=f"Central {city_name}",
            city=city_name,
            lat=lat,
            lng=lng,
            diet=diet.value,
            allergens=known_allergens,
            default_budget=budget,
        ),
    )
    token = auth.issue_token(
        session, user.id, kind="eval", ttl_hours=get_settings().eval_token_ttl_hours
    )
    await session.commit()
    return token.value
