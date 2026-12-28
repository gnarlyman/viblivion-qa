import itertools
import os

import pytest

from vibqa.play import bestiary, kinds

_TESTS = itertools.count()
LASTING = {"000C8924": 20.0, "000C8BC9": 30.0, "000C8BCD": 45.0, "000C8BCE": 30.0, "0018BA22": 20.0,
           "000C8BCB": 40.0, "0018BA25": 30.0}
_CALLS = {base: f"Z{i:03}" for i, base in enumerate(LASTING)}
_THROWS = (0, (("FIDG", 6, 0, 2),))
BOOK = bestiary.Book(  # some kinds as the game's data has them
    actors={
        0x00092D9A: ("Dremora Caitiff", True, 0.0, (0xA0, 1), (9,)),
        0x0002D802: ("Scamp", False, 15.0, (1,), ()),
        0x000C8924: ("Scamp", False, 12.0, (1,), ()),
        0x000C8BCD: ("Clannfear", False, 40.0, (), ()),
        0x00033E70: ("Ghost", False, 0.0, (2, 3), ()),
        0x000C5401: ("Will-o-the-Wisp", False, 0.0, (4,), ()),
        0x00098304: ("Wraith", False, 20.0, (2, 3), ()),
        0x0003D792: ("Troll", False, 12.0, (5,), ()),
    },
    spells={
        1: _THROWS, 2: (0, (("FRDG", 10, 0, 1), ("FRDG", 10, 0, 2))),
        3: (4, (("RSFR", 100, 0, 0), ("RSPO", 100, 0, 0), ("RSNW", 100, 0, 0))),
        4: (0, (("ABHE", 30, 0, 1),)), 5: (4, (("WKFI", 50, 0, 0), ("REHE", 2, 0, 0))),
        **{0x100 + i: (0, ((code, 0, int(LASTING[base]), 0),))
           for i, (base, code) in enumerate(_CALLS.items())},
    },
    lists={0xA0: (True, tuple((1 + 3 * i, 0x100 + i) for i in range(len(_CALLS))))},
    arms=frozenset({9}), conjured={code: base for base, code in _CALLS.items()}, lasting=LASTING)


@pytest.fixture(autouse=True)
def own_bestiary():
    """What the fight code knows of the kinds of enemies. A session reads it from the game's master file."""
    before = bestiary.BOOK
    yield bestiary.use(BOOK)
    bestiary.use(before)


@pytest.fixture(autouse=True)
def own_fights(monkeypatch, tmp_path_factory):
    """What was learned in the fights of one test is not known in the next (AI-639)."""
    monkeypatch.setattr(kinds, "HOME", f"_characters_{next(_TESTS)}")
    monkeypatch.setattr(kinds, "START", kinds.START.with_name("none.json"))


@pytest.fixture(autouse=True)
def own_environment():
    """A session sets the switches of the fight code for its whole process. In the tests those of one would
    reach the next (AI-627)."""
    before = dict(os.environ)
    yield
    for name in os.environ.keys() - before.keys():
        del os.environ[name]
    os.environ.update(before)


@pytest.fixture(autouse=True)
def no_messages(monkeypatch):
    """A crash made up for a test must not reach a lead through the web server that runs here."""
    from vibqa.ops import crash_dispatch

    monkeypatch.setattr(crash_dispatch, "send_ops_peer_message", lambda *args, **kwargs: {"ok": True})
