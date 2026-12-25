from fastapi import APIRouter

from app.api.deps import CurrentAuth, SessionDep
from app.schemas.profile import ProfileResponse, ProfileUpdate
from app.services import profile

router = APIRouter(prefix="/api/profile", tags=["profile"])


@router.get("")
async def get_profile(current: CurrentAuth, session: SessionDep) -> ProfileResponse:
    found = await profile.require_profile(session, current.user_id)
    return ProfileResponse.model_validate(found)


@router.put("")
async def put_profile(
    body: ProfileUpdate, current: CurrentAuth, session: SessionDep
) -> ProfileResponse:
    saved = await profile.save(session, current.user_id, body)
    return ProfileResponse.model_validate(saved)
