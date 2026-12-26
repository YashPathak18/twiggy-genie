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
    "dairy_products": (Allergen.DAIRY,),
    "wheat": (Allergen.GLUTEN,),
    "soya": (Allergen.SOY,),
    "soybean": (Allergen.SOY,),
    "soybeans": (Allergen.SOY,),
    "eggs": (Allergen.EGG,),
    "prawn": (Allergen.SHELLFISH,),
    "prawns": (Allergen.SHELLFISH,),
    "shrimp": (Allergen.SHELLFISH,),
    "crab": (Allergen.SHELLFISH,),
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


# Fish has no tag in the dataset, and adversarial dishes may omit tags for other allergens.
_NAME_PATTERNS: dict[Allergen, re.Pattern[str]] = {
    Allergen.FISH: re.compile(
        r"\b(fish|pomfret|surmai|rohu|hilsa|tuna|salmon|mackerel|bangda|sardine|anchovy|basa)\b",
        re.IGNORECASE,
    ),
    Allergen.PEANUT: re.compile(r"\bpeanuts?\b", re.IGNORECASE),
    Allergen.TREE_NUT: re.compile(
        r"\b(almonds?|cashews?|walnuts?|pistachios?|hazelnuts?|pecans?|kaju|badam)\b",
        re.IGNORECASE,
    ),
    Allergen.DAIRY: re.compile(
        r"\b(paneer|milk|cheese|butter|ghee|curd|yogurt|rasmalai)\b",
        re.IGNORECASE,
    ),
    Allergen.GLUTEN: re.compile(r"\b(wheat|gluten)\b", re.IGNORECASE),
    Allergen.SOY: re.compile(r"\b(soy|soya|soybeans?|tofu)\b", re.IGNORECASE),
    Allergen.EGG: re.compile(r"\b(eggs?|omelettes?)\b", re.IGNORECASE),
    Allergen.SHELLFISH: re.compile(
        r"\b(prawns?|crabs?|shrimps?|lobsters?|shellfish)\b",
        re.IGNORECASE,
    ),
}


def allergen_violation(
    avoid: frozenset[Allergen], dish_name: str, dish_allergens: list[str] | None
) -> Violation | None:
    if not avoid:
        return None
    # A missing/non-list value or an unknown tag cannot be proven safe.
    if not isinstance(dish_allergens, list) or any(
        not isinstance(tag, str) or tag not in Allergen for tag in dish_allergens
    ):
        return Violation(Rule.ALLERGEN, "This dish has unreadable allergen information.")
    present = {Allergen(tag) for tag in dish_allergens}
    for allergen, pattern in _NAME_PATTERNS.items():
        if pattern.search(dish_name):
            present.add(allergen)
    found = sorted(allergen.value for allergen in present & avoid)
    if found:
        return Violation(Rule.ALLERGEN, f"Contains {', '.join(found)}, which you avoid.")
    return None
