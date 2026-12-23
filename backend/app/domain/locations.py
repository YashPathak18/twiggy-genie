"""Common alternative spellings of the cities we serve."""

_ALIASES = {
    "bangalore": "bengaluru",
    "bombay": "mumbai",
    "madras": "chennai",
    "new delhi": "delhi",
    "poona": "pune",
}


def city_key(value: str) -> str:
    key = " ".join(value.split()).lower()
    return _ALIASES.get(key, key)
