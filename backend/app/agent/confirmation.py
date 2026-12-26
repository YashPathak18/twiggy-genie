"""What counts as a yes, and the summaries the user says yes to. No model is involved."""

import re
from typing import Any

_PHRASE = (
    r"(?:yes|yeah|yep|yup|sure|haan|confirm(?:ed)?(?: it| the order)?|go ahead|do it|"
    r"place(?: it| the order| my order| order))"
)
_CLEAR_YES = re.compile(
    rf"^(?:(?:ok|okay)[ ,]+)?{_PHRASE}(?:[ ,]+(?:{_PHRASE}|please|thanks))*[ .!]*$"
)


def is_clear_yes(text: str) -> bool:
    """The whole message must be a yes. "Yes but make it two" is a change, not consent."""
    return bool(_CLEAR_YES.match(" ".join(text.lower().split())))


def preview_summary(preview: dict[str, Any]) -> str:
    lines = [f"Here is your order from {preview['restaurant_name']}:"]
    lines += [
        f"  {i['quantity']} x {i['name']} - ₹{i['unit_price'] * i['quantity']}"
        for i in preview["items"]
    ]
    lines.append(f"Total: ₹{preview['total']}")
    lines.append(f"Deliver to: {preview['address']} (about {preview['eta_minutes']} minutes)")
    lines += [f"Note: {warning}" for warning in preview["warnings"]]
    lines.append('Reply "yes" to place it.')
    return "\n".join(lines)


def placed_summary(order: dict[str, Any]) -> str:
    return (
        f"Order placed. ID {order['order_id']}, total ₹{order['total']}, "
        f"arriving in about {order['eta_minutes']} minutes."
    )
