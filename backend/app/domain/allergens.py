"""Turn what a user typed into known allergens. Anything unknown is refused, never ignored."""

import re

from app.domain.violations import Rule, Violation
from app.domain.vocabulary import Allergen

# Synonyms may only widen a restriction, never narrow it.
_SYNONYMS: dict[str, tuple[Allergen, ...]] = {
    "nut": (Allergen.PEANUT, Allergen.TREE_NUT),
    "nuts": (Allergen.PEANUT, Allergen.TREE_NUT),
    "peanuts": (Allergen.PEANUT,),
    "tree_nuts": (Allergen.TREE_NUT,),
    "milk": (Allergen.DAIRY,),
    "lactose": (Allergen.DAIRY,),
    "wheat": (Allergen.GLUTEN,),
    "soya": (Allergen.SOY,),
    "eggs": (Allergen.EGG,),
}


class UnknownAllergenError(ValueError):
    pass


def normalize_allergens(values: list[str]) -> list[str]:
    found: set[Allergen] = set()
    for value in values:
        key = value.strip().lower().replace("-", "_").replace(" ", "_")
        if key in _SYNONYMS:
            found.update(_SYNONYMS[key])
        elif key in Allergen:
            found.add(Allergen(key))
        else:
            raise UnknownAllergenError(value)
    return sorted(allergen.value for allergen in found)


# Fish has no tag in the dataset, so these words in a dish name count as fish.
_FISH_NAME = re.compile(
    r"\b(fish|pomfret|surmai|rohu|hilsa|tuna|salmon|mackerel|bangda|sardine|anchovy|basa)\b",
    re.IGNORECASE,
)


def allergen_violation(
    avoid: frozenset[Allergen], dish_name: str, dish_allergens: list[str] | None
) -> Violation | None:
    if not avoid:
        return None
    # A missing list or a tag we do not understand cannot be proven safe.
    if dish_allergens is None or any(tag not in Allergen for tag in dish_allergens):
        return Violation(Rule.ALLERGEN, "This dish has unreadable allergen information.")
    present = {Allergen(tag) for tag in dish_allergens}
    if _FISH_NAME.search(dish_name):
        present.add(Allergen.FISH)
    found = sorted(allergen.value for allergen in present & avoid)
    if found:
        return Violation(Rule.ALLERGEN, f"Contains {', '.join(found)}, which you avoid.")
    return None
