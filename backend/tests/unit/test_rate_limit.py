from app.core.rate_limit import RateLimiter


def test_limit_applies_per_key_and_resets_after_the_window() -> None:
    now = [0.0]
    limiter = RateLimiter(clock=lambda: now[0])

    assert [limiter.allow("a", 2) for _ in range(3)] == [True, True, False]
    assert limiter.allow("b", 2)

    now[0] = 60.0
    assert limiter.allow("a", 2)
