from dataclasses import replace

import pytest
from research.behavior_memory.history import KINDS, VOCAB, WIDTH, History, Opportunity


def test_public() -> None:
    h = History()
    events = [
        Opportunity(1, 0, 3, KINDS[0], 5, quantities=(("captain", 1),)),
        Opportunity(1, 1, 3, KINDS[1], 2, True, True),
        Opportunity(1, 2, 3, KINDS[2], 1, quantities=(("corn", 2),), mandatory=True),
        Opportunity(1, 3, 3, KINDS[3], 0),
        Opportunity(1, 4, 3, KINDS[4], 3, quantities=(("coffee", 3),)),
    ]
    for e in events:
        h.add(e)
        h.add(e)
    assert all(not any(x) for x in h.features(0))
    with pytest.raises(ValueError):
        h.add(replace(events[0], player=2))
    with pytest.raises(ValueError):
        h.close(6)
    h.close(5)
    row = h.features(3)[0]
    assert row == h.features(0)[3]
    assert row[6 + VOCAB.index("captain")] == 1
    for i, index in enumerate((0, 2, 1, 3, 1)):
        assert row[1 + i * WIDTH + index] == 1
    assert h.features(3)[1][5] == 1
    assert row[6 + 4 * WIDTH + VOCAB.index("coffee")] == 3
    with pytest.raises(ValueError):
        h.add(events[0])
    h.close(0)
    assert h.features(3)[4] == row
    h.close(0)
    assert row not in h.features(3)


@pytest.mark.parametrize(
    "event",
    [
        Opportunity(1, 0, 0, KINDS[4], 2, True, True),
        Opportunity(1, 0, 1, KINDS[1], 0, False, True),
        Opportunity(1, 0, 0, KINDS[3], 2, quantities=(("secret", 1),)),
        Opportunity(1, 0, 3, KINDS[2], None, quantities=(("coffee", 1),)),
    ],
)
def test_bad(event: Opportunity) -> None:
    h = History()
    with pytest.raises(ValueError):
        h.add(event)
    assert not h.pending


def test_worker() -> None:
    x = Opportunity(1, 0, 1, KINDS[3], 2, quantities=(("workers", 3),))
    assert x.vector()[-2] == 3
    assert replace(x, kind=KINDS[1], quantities=(("small_market", 1),)).vector()[0] == 1
    assert Opportunity(1, 0, 2, KINDS[1], 1, True, True).vector()[1] == 1
