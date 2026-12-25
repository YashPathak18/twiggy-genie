from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentAuth, SessionDep
from app.schemas.catalog import MenuResponse, SearchFilters, SearchResponse
from app.services import catalog

router = APIRouter(prefix="/api/restaurants", tags=["restaurants"])


@router.get("")
async def search(
    filters: Annotated[SearchFilters, Query()], current: CurrentAuth, session: SessionDep
) -> SearchResponse:
    return await catalog.search(session, current.user_id, filters)


@router.get("/{restaurant_id}/menu")
async def menu(restaurant_id: str, current: CurrentAuth, session: SessionDep) -> MenuResponse:
    return await catalog.menu(session, current.user_id, restaurant_id)
