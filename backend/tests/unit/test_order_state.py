import pytest

from app.domain.order_state import SEQUENCE, schedule


@pytest.mark.parametrize("eta", [1, 3, 10, 45])
def test_every_status_happens_once_and_in_order(eta: int) -> None:
    steps = schedule(eta)
    minutes = [minute for _, minute in steps]

    assert [status for status, _ in steps] == list(SEQUENCE)
    assert minutes == sorted(set(minutes))
