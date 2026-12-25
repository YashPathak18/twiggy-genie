"""What one user may not eat, and the single check every dish must pass."""

from dataclasses import dataclass
from typing import Protocol

from app.domain.allergens import allergen_violation, normalize_allergens
from app.domain.diet import STRICTNESS, diet_violation
from app.domain.violations import Violation
from app.domain.vocabulary import Allergen, Diet


class DishFacts(Protocol):
    name: str
    veg_type: str
    jain_friendly: bool
    allergens: list[str]


@dataclass(frozen=True)
class Restrictions:
    diet: Diet
    allergens: frozenset[Allergen]

    @classmethod
    def parse(cls, diet: str, allergens: list[str]) -> "Restrictions":
        """Raises ValueError on anything unknown, so bad data never means "no limits"."""
        known = frozenset(Allergen(a) for a in normalize_allergens(allergens))
        return cls(Diet(diet), known)

    def tightened(
        self, diet: Diet | None = None, allergens: frozenset[Allergen] = frozenset()
    ) -> "Restrictions":
        """Add limits said in chat. Nothing here can relax the profile."""
        stricter = min(self.diet, diet or self.diet, key=STRICTNESS.__getitem__)
        return Restrictions(stricter, self.allergens | allergens)

    def violations(self, dish: DishFacts) -> list[Violation]:
        found = (
            diet_violation(self.diet, dish.veg_type, dish.jain_friendly, dish.allergens),
            allergen_violation(self.allergens, dish.name, dish.allergens),
        )
        return [violation for violation in found if violation is not None]
