"""A combat observation belongs to exactly one play session."""

from tests.test_play_companions import DAR_MA, _obs
from vibqa.play import navguide, prospects, reach
from vibqa.play.combat import combat_memory


class Session:
    __slots__ = ("combat_memory", "cur", "_stash")


def test_reach_and_prospects_share_one_registry_without_dynamic_attributes():
    s = Session()
    s.cur = _obs(100)
    reach.observe(s, s.cur)
    registry = s.combat_memory.companions
    assert registry.known == {DAR_MA: 100}
    assert prospects.helped(s, s.cur)
    assert s.cur["nearby"][1]["at_companion"] == s.cur["nearby"][0]["ref"]
    assert not prospects.helped(Session(), s.cur)

    s.cur = _obs(110, her={"dead": 1})
    reach.observe(s, s.cur)
    assert s.combat_memory.companions is registry
    assert not registry.known
    assert not prospects.helped(s, s.cur)
    assert "at_companion" not in s.cur["nearby"][1]


def test_carry_is_consumed_once_and_swing_history_is_bounded():
    s = Session()
    navguide.note_trail(s, _obs(100))
    memory = combat_memory(s)
    assert memory.trail == [("0x1", [0.0, 0.0, 0.0])]
    memory.kite_carry = {"ref": "0002813E"}
    for i in range(100):
        memory.swing_trail.append([i, 0, 0])
    assert len(memory.swing_trail) == 60
    assert memory.swing_trail[0] == [40, 0, 0]
    assert combat_memory(s).take_carry() == {"ref": "0002813E"}
    assert memory.take_carry() is None
    assert not combat_memory(Session()).swing_trail


def test_pace_uses_restored_stash_without_reusing_it_after_reset():
    s = Session()
    prior = [100.0, 12.0, 30.0, 10.0]
    s._stash = {"fight_pace": prior}
    assert prospects._pace(s) is prior
    assert s.combat_memory.fight_pace is prior
    s._stash = {}
    assert prospects._pace(s) is s._stash["fight_pace"]
    assert s.combat_memory.fight_pace is not prior
    assert prior == [100.0, 12.0, 30.0, 10.0]
