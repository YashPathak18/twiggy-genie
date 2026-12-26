from app.domain.violations import Rule, Violation
from app.domain.vocabulary import Allergen, Diet, VegType

# Each diet allows a subset of the next, so the lower number is the stricter one.
STRICTNESS = {Diet.JAIN: 0, Diet.VEG: 1, Diet.EGGETARIAN: 2, Diet.NONVEG: 3}


def diet_violation(
    diet: Diet, veg_type: str, jain_friendly: bool, dish_allergens: list[str] | None
) -> Violation | None:
    if diet is Diet.NONVEG:
        return None
    if not isinstance(dish_allergens, list) or any(not isinstance(t, str) for t in dish_allergens):
        return Violation(Rule.DIET, f"Not allowed on a {diet.value} diet.")
    tags = set(dish_allergens)
    # The allergen tags are a second check against a wrongly labelled dish.
    if diet is Diet.EGGETARIAN:
        allowed = veg_type in (VegType.VEG, VegType.EGG) and Allergen.SHELLFISH not in tags
    else:
        allowed = veg_type == VegType.VEG and not tags & {Allergen.EGG, Allergen.SHELLFISH}
        if diet is Diet.JAIN:
            allowed = allowed and jain_friendly
    if allowed:
        return None
    return Violation(Rule.DIET, f"Not allowed on a {diet.value} diet.")
