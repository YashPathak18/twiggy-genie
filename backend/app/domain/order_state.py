"""The order lifecycle, and the simulated schedule that moves it along."""

from app.domain.vocabulary import OrderStatus

SEQUENCE = (
    OrderStatus.PLACED,
    OrderStatus.ACCEPTED,
    OrderStatus.PREPARING,
    OrderStatus.OUT_FOR_DELIVERY,
    OrderStatus.DELIVERED,
)
CANCELLABLE = (OrderStatus.PLACED, OrderStatus.ACCEPTED)


def schedule(eta_minutes: int) -> list[tuple[OrderStatus, int]]:
    """Each status with the minute after placing at which it starts."""
    out_for_delivery = max(3, eta_minutes * 2 // 3)
    minutes = (0, 1, 2, out_for_delivery, max(eta_minutes, out_for_delivery + 1))
    return list(zip(SEQUENCE, minutes, strict=True))
