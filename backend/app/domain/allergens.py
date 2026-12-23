"""Turn what a user typed into known allergens. Anything unknown is refused, never ignored."""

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
