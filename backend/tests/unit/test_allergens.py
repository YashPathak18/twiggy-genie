import pytest

from app.domain.allergens import UnknownAllergenError, normalize_allergens
from app.domain.locations import city_key


def test_synonyms_and_spelling_variants_are_normalized() -> None:
    assert normalize_allergens([" Nuts ", "Tree Nut", "milk"]) == ["dairy", "peanut", "tree_nut"]


def test_unknown_allergen_is_refused_not_dropped() -> None:
    with pytest.raises(UnknownAllergenError):
        normalize_allergens(["peanut", "sesame"])


def test_city_aliases() -> None:
    assert city_key(" Bangalore ") == "bengaluru"
    assert city_key("New  Delhi") == "delhi"
