from mock_crm.ratelimit import RateLimiter


def test_allows_up_to_limit_then_blocks():
    limiter = RateLimiter(limit_per_min=3)
    assert [limiter.allow() for _ in range(4)] == [True, True, True, False]


def test_force_block_overrides_normal_allowance():
    limiter = RateLimiter(limit_per_min=100)
    limiter.force_block(2)
    assert [limiter.allow() for _ in range(3)] == [False, False, True]


def test_set_limit_takes_effect_immediately():
    limiter = RateLimiter(limit_per_min=1)
    assert limiter.allow() is True
    assert limiter.allow() is False
    limiter.set_limit(10)
    assert limiter.allow() is True
