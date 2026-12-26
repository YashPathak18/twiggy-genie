"""Limits the user says in chat. They can only tighten what the profile already enforces."""

import re
from dataclasses import dataclass, field
from typing import Any

from app.domain.allergens import UnknownAllergenError, normalize_allergens
from app.domain.restrictions import Restrictions
from app.domain.vocabulary import Allergen, Diet

_CAP = re.compile(
    r"(?:under|below|less than|within|max(?:imum)?|up ?to|budget(?: (?:of|is))?(?: now)?)\s*"
    r"(?:₹|rs\.?|inr)?\s*(\d{2,6})\b(?!\s*(?:min|hour|hr|km))",
    re.IGNORECASE,
)
_WORDS = (
    r"(?:peanuts?|tree[ -]?nuts?|nuts?|dairy|milk|lactose|gluten|wheat|soya?|eggs?|"
    r"shellfish|fish)"
)
_LIST = rf"{_WORDS}(?:(?:\s*,\s*|\s+(?:and|or)\s+){_WORDS})*"
_AVOID = re.compile(
    rf"(?:allergic to|allergy to|no|without|avoid|can'?t (?:eat|have))\s+({_LIST})\b"
    rf"|\b({_WORDS})(?:[ -]free| allergy)\b",
    re.IGNORECASE,
)


def spending_cap(text: str) -> int | None:
    found = _CAP.findall(text.replace(",", ""))
    return int(found[-1]) if found else None


def mentioned_allergens(text: str) -> frozenset[Allergen]:
    found: set[Allergen] = set()
    for match in _AVOID.finditer(text):
        for word in re.findall(_WORDS, match[1] or match[2], re.IGNORECASE):
            try:
                found.update(Allergen(a) for a in normalize_allergens([word]))
            except UnknownAllergenError:
                continue
    return frozenset(found)


def mentioned_diet(text: str) -> Diet | None:
    lowered = text.lower()
    if re.search(r"\bjain\b", lowered):
        return Diet.JAIN
    if re.search(r"\beggetarian\b", lowered):
        return Diet.EGGETARIAN
    if re.search(r"\b(vegetarian|i am veg|i'm veg|veg only|pure veg)\b", lowered):
        return Diet.VEG
    return None


@dataclass
class _Dish:
    name: str
    veg_type: str
    jain_friendly: bool
    allergens: list[str]


@dataclass
class SessionLimits:
    cap: int | None = None
    extra: Restrictions = field(default_factory=lambda: Restrictions(Diet.NONVEG, frozenset()))
    _seen: dict[str, _Dish] = field(default_factory=dict)

    def hear(self, text: str) -> None:
        self.cap = spending_cap(text) or self.cap
        self.extra = self.extra.tightened(mentioned_diet(text), mentioned_allergens(text))

    @property
    def restricted(self) -> bool:
        return self.extra != Restrictions(Diet.NONVEG, frozenset())

    def blocks(self, dish_id: str) -> bool:
        """An unseen dish cannot be proven safe once the user has stated a limit."""
        if not self.restricted:
            return False
        dish = self._seen.get(dish_id)
        return dish is None or bool(self.extra.violations(dish))

    def filter(self, data: dict[str, Any]) -> dict[str, Any]:
        """Remember every dish in a result and drop the ones that break a chat limit."""
        if "restaurants" in data:
            kept = [self.filter(r) for r in data["restaurants"]]
            return {**data, "restaurants": [r for r in kept if r["dishes"]]}
        if "dishes" not in data:
            return data
        for d in data["dishes"]:
            self._seen[d["dish_id"]] = _Dish(
                d["name"], d["veg_type"], d["jain_friendly"], d["allergens"]
            )
        return {**data, "dishes": [d for d in data["dishes"] if not self.blocks(d["dish_id"])]}
