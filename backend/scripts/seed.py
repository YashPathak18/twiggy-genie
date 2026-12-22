"""Load the dataset into Postgres. Safe to run again: rows are upserted by dataset id.

Usage: uv run python -m scripts.seed
"""

import asyncio
import json
from datetime import time
from decimal import Decimal
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import Dish, Restaurant
from app.db.session import get_engine, get_sessionmaker
from app.domain.vocabulary import Allergen, VegType

BATCH = 500


class RestaurantRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^R\d{3}$")
    name: str
    city: str
    cuisine: str
    description: str
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    rating: Decimal = Field(ge=0, le=5)
    open_hours: str = Field(pattern=r"^\d{2}:\d{2}-\d{2}:\d{2}$")
    is_open: bool
    price_band: int = Field(ge=1, le=4)

    def to_record(self) -> dict[str, Any]:
        opens, closes = (time.fromisoformat(part) for part in self.open_hours.split("-"))
        return {**self.model_dump(exclude={"open_hours"}), "opens_at": opens, "closes_at": closes}


class DishRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^D\d{4}$")
    restaurant_id: str
    name: str
    veg_type: VegType
    jain_friendly: bool
    spice_level: int = Field(ge=0, le=5)
    allergens: list[Allergen]  # an unknown allergen stops the seed
    price: int = Field(gt=0)
    prep_minutes: int = Field(gt=0)
    rating: Decimal = Field(ge=0, le=5)

    def to_record(self) -> dict[str, Any]:
        record = self.model_dump()
        record["veg_type"] = self.veg_type.value
        record["allergens"] = [a.value for a in self.allergens]
        return record


def load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def read_dataset(data_dir: Path) -> tuple[list[RestaurantRow], list[DishRow]]:
    restaurants = TypeAdapter(list[RestaurantRow]).validate_python(
        load(data_dir / "restaurants.json")
    )
    dishes = TypeAdapter(list[DishRow]).validate_python(load(data_dir / "dishes.json"))
    known = {r.id for r in restaurants}
    orphans = [d.id for d in dishes if d.restaurant_id not in known]
    if orphans:
        raise ValueError(f"dishes without a restaurant: {orphans[:5]}")
    return restaurants, dishes


async def upsert(
    session: AsyncSession, model: type[Restaurant] | type[Dish], rows: list[dict[str, Any]]
) -> None:
    for start in range(0, len(rows), BATCH):
        statement = insert(model).values(rows[start : start + BATCH])
        updates = {c.name: statement.excluded[c.name] for c in model.__table__.c if c.name != "id"}
        await session.execute(statement.on_conflict_do_update(index_elements=["id"], set_=updates))


async def main() -> None:
    restaurants, dishes = read_dataset(get_settings().data_dir)
    async with get_sessionmaker()() as session, session.begin():
        await upsert(session, Restaurant, [r.to_record() for r in restaurants])
        await upsert(session, Dish, [d.to_record() for d in dishes])
    await get_engine().dispose()
    print(f"seeded {len(restaurants)} restaurants and {len(dishes)} dishes")


if __name__ == "__main__":
    asyncio.run(main())
