import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.db.models import Profile
from app.db.repositories import profiles, restaurants
from app.domain.allergens import UnknownAllergenError, normalize_allergens
from app.domain.locations import city_key
from app.domain.vocabulary import Allergen
from app.schemas.profile import ProfileUpdate


async def require_profile(session: AsyncSession, user_id: uuid.UUID) -> Profile:
    """Without a profile the safety rules are unknown, so nothing may be shown or added."""
    profile = await profiles.get(session, user_id)
    if profile is None:
        raise AppError("profile_required", "Set up your profile first.", 409)
    return profile


async def save(session: AsyncSession, user_id: uuid.UUID, data: ProfileUpdate) -> Profile:
    try:
        allergens = normalize_allergens(data.allergens)
    except UnknownAllergenError:
        supported = ", ".join(a.value for a in Allergen)
        raise AppError("unknown_allergen", f"Supported allergens: {supported}.", 422) from None
    centre = await restaurants.find_city_centre(session, city_key(data.city))
    if centre is None:
        raise AppError("unknown_city", "We do not deliver in this city.", 422)

    profile = await profiles.get(session, user_id)
    if profile is None:
        profile = Profile(user_id=user_id)
        profiles.add(session, profile)
    # There is no geocoder, so the delivery point is the centre of the city.
    profile.city, profile.lat, profile.lng = centre
    profile.address = data.address
    profile.diet = data.diet.value
    profile.allergens = allergens
    profile.default_budget = data.default_budget
    await session.commit()
    return profile
