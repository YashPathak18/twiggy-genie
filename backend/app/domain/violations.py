from dataclasses import dataclass
from enum import StrEnum


class Rule(StrEnum):
    """Stable error codes, returned by REST and MCP."""

    ALLERGEN = "allergen_blocked"
    DIET = "diet_blocked"
    CLOSED = "restaurant_closed"
    OVER_CAP = "over_cap"


@dataclass(frozen=True)
class Violation:
    rule: Rule
    message: str
