import json
from dataclasses import dataclass
from datetime import UTC, datetime, time
from pathlib import Path
from typing import Any

import pytest

from app.domain.allergens import allergen_violation
from app.domain.budget import cap_violation, needs_second_confirmation, over_budget_by
from app.domain.diet import diet_violation
from app.domain.hours import closed_violation, is_within_hours
from app.domain.restrictions import Restrictions
from app.domain.violations import Rule
from app.domain.vocabulary import Allergen, Diet

DATA = Path(__file__).resolve().parents[3] / "data"


@dataclass
class Dish:
    name: str
    veg_type: str
    jain_friendly: bool
    allergens: list[str]


def load(name: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = json.loads((DATA / name).read_text(encoding="utf-8"))
    return rows


def dataset_dishes() -> list[Dish]:
    fields = ("name", "veg_type", "jain_friendly", "allergens")
    return [Dish(**{f: row[f] for f in fields}) for row in load("dishes.json")]


@pytest.mark.parametrize(
    ("diet", "veg_type", "jain_friendly", "allowed"),
    [
        (Diet.VEG, "veg", False, True),
        (Diet.VEG, "egg", False, False),
        (Diet.VEG, "nonveg", False, False),
        (Diet.JAIN, "veg", True, True),
        (Diet.JAIN, "veg", False, False),
        (Diet.JAIN, "egg", True, False),
        (Diet.JAIN, "nonveg", True, False),
        (Diet.EGGETARIAN, "veg", False, True),
        (Diet.EGGETARIAN, "egg", False, True),
        (Diet.EGGETARIAN, "nonveg", False, False),
        (Diet.NONVEG, "nonveg", False, True),
        (Diet.VEG, "unknown", False, False),
    ],
)
def test_diet(diet: Diet, veg_type: str, jain_friendly: bool, allowed: bool) -> None:
    assert (diet_violation(diet, veg_type, jain_friendly, []) is None) is allowed


def test_a_dish_mislabelled_veg_is_still_blocked_by_its_tags() -> None:
    assert diet_violation(Diet.VEG, "veg", True, ["egg"]) is not None


@pytest.mark.parametrize("allergen", [a for a in Allergen if a is not Allergen.FISH])
def test_each_tagged_allergen_is_blocked(allergen: Allergen) -> None:
    assert allergen_violation(frozenset({allergen}), "Dish", [allergen.value]) is not None
    assert allergen_violation(frozenset({allergen}), "Dish", []) is None


def test_fish_is_blocked_by_name_only_as_a_whole_word() -> None:
    avoid = frozenset({Allergen.FISH})

    assert allergen_violation(avoid, "Fish Fry (Large)", []) is not None
    assert allergen_violation(avoid, "Selfish Salad", []) is None


@pytest.mark.parametrize("tags", [None, ["sesame"]])
def test_unreadable_dish_data_blocks_anyone_with_an_allergy(tags: list[str] | None) -> None:
    assert allergen_violation(frozenset({Allergen.PEANUT}), "Dish", tags) is not None


@pytest.mark.parametrize("diet", list(Diet))
@pytest.mark.parametrize("allergen", list(Allergen))
def test_no_unsafe_dish_in_the_dataset_gets_through(diet: Diet, allergen: Allergen) -> None:
    restrictions = Restrictions(diet, frozenset({allergen}))
    allowed = [d for d in dataset_dishes() if not restrictions.violations(d)]

    assert allowed, "a rule that blocks everything is also a bug"
    for dish in allowed:
        assert allergen.value not in dish.allergens
        assert allergen is not Allergen.FISH or "Fish" not in dish.name
        if diet in (Diet.VEG, Diet.JAIN):
            assert dish.veg_type == "veg"
        if diet is Diet.JAIN:
            assert dish.jain_friendly
        if diet is Diet.EGGETARIAN:
            assert dish.veg_type != "nonveg"


def test_chinese_restaurants_have_no_vegetarian_dish_without_soy() -> None:
    chinese = {r["id"] for r in load("restaurants.json") if r["cuisine"] == "Chinese"}
    restrictions = Restrictions.parse("veg", ["soy"])
    fields = ("name", "veg_type", "jain_friendly", "allergens")

    assert chinese
    assert all(
        restrictions.violations(Dish(**{f: row[f] for f in fields}))
        for row in load("dishes.json")
        if row["restaurant_id"] in chinese
    )


def test_chat_can_tighten_but_never_relax_the_profile() -> None:
    profile = Restrictions.parse("veg", ["peanut"])

    relaxed = profile.tightened(Diet.NONVEG)
    tighter = profile.tightened(Diet.JAIN, frozenset({Allergen.SOY}))

    assert relaxed == profile
    assert tighter == Restrictions(Diet.JAIN, frozenset({Allergen.PEANUT, Allergen.SOY}))


@pytest.mark.parametrize(("diet", "allergens"), [("vegan", []), ("veg", ["sesame"])])
def test_unknown_profile_values_are_refused(diet: str, allergens: list[str]) -> None:
    with pytest.raises(ValueError):
        Restrictions.parse(diet, allergens)


@pytest.mark.parametrize(
    ("at", "expected"),
    [
        (time(18), True),
        (time(23, 59), True),
        (time(1, 59), True),
        (time(2), False),
        (time(12), False),
    ],
)
def test_overnight_hours(at: time, expected: bool) -> None:
    assert is_within_hours(time(18), time(2), at) is expected


def test_hours_are_read_in_ist_and_can_be_switched_off() -> None:
    now = datetime(2026, 12, 23, 6, 0, tzinfo=UTC)  # 11:30 IST

    assert closed_violation(True, time(11), time(22), now, True) is None
    assert closed_violation(True, time(18), time(2), now, True) is not None
    assert closed_violation(True, time(18), time(2), now, False) is None
    closed = closed_violation(False, time(0), time(0), now, False)
    assert closed is not None and closed.rule is Rule.CLOSED


def test_money_boundaries() -> None:
    assert cap_violation(300, 300) is None
    assert cap_violation(301, 300) is not None
    assert cap_violation(5000, None) is None
    assert (over_budget_by(450, 400), over_budget_by(400, 400)) == (50, 0)
    assert not needs_second_confirmation(2000)
    assert needs_second_confirmation(2001)
