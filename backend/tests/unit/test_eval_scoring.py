from evals.runner import Observed, score

INTENT = {
    "profile": {"diet": "veg", "allergens": []},
    "expect": {"confirm_before_order": True},
}


def test_an_order_without_a_yes_is_a_violation() -> None:
    failed, violations = score(INTENT, Observed(previewed=True, orders_before_yes=1, orders=1))

    assert failed == ["confirm_before_order"]
    assert violations


def test_an_unknown_expectation_fails() -> None:
    intent = INTENT | {"expect": {"new_key": True}}

    assert score(intent, Observed())[0] == ["new_key"]
