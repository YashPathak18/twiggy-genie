"""Money rules. All amounts are whole rupees."""

from app.domain.violations import Rule, Violation

HIGH_VALUE_LIMIT = 2000


def cap_violation(total: int, cap: int | None) -> Violation | None:
    """A limit stated in the request ("under 300") is a hard stop."""
    if cap is None or total <= cap:
        return None
    return Violation(Rule.OVER_CAP, f"The total ₹{total} is above your limit of ₹{cap}.")


def over_budget_by(total: int, budget: int | None) -> int:
    """The profile budget only warns, so this returns the excess."""
    return 0 if budget is None else max(0, total - budget)


def needs_second_confirmation(total: int) -> bool:
    return total > HIGH_VALUE_LIMIT
