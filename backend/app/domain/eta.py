"""Delivery estimate: kitchen time plus road travel from the restaurant."""

import math

EARTH_RADIUS_KM = 6371.0


def distance_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Straight-line (great-circle) distance."""
    d_lat = math.radians(lat2 - lat1)
    d_lng = math.radians(lng2 - lng1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(d_lng / 2) ** 2
    )
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def eta_minutes(prep_minutes: int, km: float, road_factor: float, speed_kmh: float) -> int:
    """Rounded up, so a promise is never optimistic."""
    return math.ceil(prep_minutes + km * road_factor / speed_kmh * 60)
