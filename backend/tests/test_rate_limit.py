import threading

import pytest

from app.rate_limit import Busy, RateLimiter


class FakeTime:
    now = 0.0

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def use(limiter):
    with limiter.slot():
        pass


def test_waits_for_the_oldest_request_to_expire():
    time = FakeTime()
    limiter = RateLimiter(2, 1, 20, time.clock, time.sleep)
    use(limiter)
    time.now = 50
    use(limiter)
    use(limiter)
    assert time.now == 60


def test_gives_up_when_the_wait_is_too_long_and_frees_its_slot():
    time = FakeTime()
    limiter = RateLimiter(1, 1, 20, time.clock, time.sleep)
    use(limiter)
    with pytest.raises(Busy):
        use(limiter)
    time.now = 61
    use(limiter)


def test_pause_holds_back_every_request():
    time = FakeTime()
    limiter = RateLimiter(10, 1, 20, time.clock, time.sleep)
    limiter.pause(15)
    use(limiter)
    use(limiter)
    assert time.now == 15


def test_parallel_requests_are_capped():
    limiter = RateLimiter(100, 1, 0.05)
    entered, leave = threading.Event(), threading.Event()

    def hold():
        with limiter.slot():
            entered.set()
            leave.wait(5)

    thread = threading.Thread(target=hold)
    thread.start()
    entered.wait(5)
    with pytest.raises(Busy):
        use(limiter)
    leave.set()
    thread.join()
