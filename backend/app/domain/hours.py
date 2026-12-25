from datetime import datetime, time

from app.core.clock import IST
from app.domain.violations import Rule, Violation


def is_within_hours(opens_at: time, closes_at: time, at: time) -> bool:
    """Opening is inclusive, closing exclusive. Equal times mean open all day."""
    if opens_at == closes_at:
        return True
    if opens_at < closes_at:
        return opens_at <= at < closes_at
    return at >= opens_at or at < closes_at  # overnight, such as 18:00 to 02:00


def closed_violation(
    is_open: bool, opens_at: time, closes_at: time, now: datetime, enforce_hours: bool
) -> Violation | None:
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    if not is_open:
        return Violation(Rule.CLOSED, "This restaurant is closed.")
    if enforce_hours and not is_within_hours(opens_at, closes_at, now.astimezone(IST).time()):
        hours = f"{opens_at:%H:%M} to {closes_at:%H:%M} IST"
        return Violation(Rule.CLOSED, f"This restaurant only takes orders from {hours}.")
    return None
