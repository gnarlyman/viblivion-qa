import pytest

from vibqa.play import judge


def test_guild_access_needs_membership_and_the_actual_tool():
    def check(stages, count):
        end = dict(mode=1, hp=50, watch={"q0002CD10": {"done": stages}, "i000105E3": count})
        return judge.judge_success(
            [dict(turn=1, actor="model", before={}, after=end)],
            judge.load_goal("mages_guild"),
            forced_stop=False,
        )["verdict"]

    assert check([50], 1) == "passed"
    assert check([24], 1) == "failed"
    assert check([50], 0) == "failed"


def test_brewing_requires_real_consumption_and_a_new_product_retained_in_game():
    def sample(menu, a, b, output, complete=True):
        items = [
            {"id": fid, "ft": ft, "count": n}
            for fid, ft, n in [("FF000123", 40, output), ("0A", 25, a), ("0B", 25, b)]
            if n
        ]
        return {
            "mode": 2 if menu else 1,
            "hp": 100,
            "top_menu": menu,
            "watch": {"i000105E3": 1},
            "possessions": dict(items=items, items_complete=complete),
        }

    def check(start, after, finish):
        turns = [
            dict(turn=1, actor="model", before=start, after=after),
            dict(turn=2, actor="model", before=after, after=finish),
        ]
        return judge.judge_success(turns, judge.load_goal("field_alchemy"), forced_stop=False)

    start, crafted, end = sample(1040, 1, 1, 2), sample(1040, 0, 0, 3), sample(0, 0, 0, 3)
    good = check(start, crafted, end)
    assert good["verdict"] == "passed"
    assert good["checks"]["brewed_forms"] == ["FF000123"]
    assert good["checks"]["complete_turn"] == 2
    for invalid in [
        sample(1008, 1, 1, 2),  # container transfer
        sample(1040, 1, 1, 2, False),  # partial inventory
        sample(1040, 2, 0, 2),  # two of a single type
        sample(1040, 1, 1, 3),  # no new bottle
    ]:
        assert check(invalid, crafted, end)["verdict"] == "failed"
    assert check(start, crafted, crafted)["verdict"] == "failed"
    assert check(start, crafted, sample(0, 0, 0, 2))["verdict"] == "failed"


def _guild(joined=True, stages=(), gold=2, mode=1):
    return dict(
        mode=mode,
        hp=100,
        watch={
            "q00024298": {"done": [25, 100] if joined else [25]},
            "q00027F8E": {"done": list(stages)},
            "i0000000F": gold,
        },
    )


def _contract(start, end):
    goal = judge.load_goal("desolate_mine")
    return judge.judge_success(
        [dict(turn=1, actor="model", before=start, after=end)], goal, forced_stop=False
    )["verdict"]


@pytest.mark.parametrize("outcome", [100, 110])
def test_guild_work_requires_membership_delivery_clearance_and_a_paid_ending(outcome):
    steps = [10, 20, 30, 40, outcome]
    start = _guild(joined=False)
    finish = _guild(stages=steps, gold=82)
    assert _contract(start, finish) == "passed"
    assert _contract(_guild(stages=steps[:-1]), finish) == "passed"
    assert _contract(finish, _guild(stages=steps, gold=84)) == "failed"
    assert _contract(start, _guild(joined=False, stages=steps, gold=82)) == "failed"
    assert _contract(start, _guild(stages=steps, gold=2)) == "failed"
    assert _contract(start, _guild(stages=steps, gold=82, mode=2)) == "failed"
    for missing in steps:
        assert _contract(start, _guild(stages=[s for s in steps if s != missing], gold=82)) == "failed"


def test_payment_is_observed_at_turn_in_even_if_balance_changed_during_the_contract():
    clear = [10, 20, 30, 40]

    def judge_wages(before, after):
        returning = _guild(stages=clear, gold=before)
        paid = _guild(stages=[*clear, 100], gold=after, mode=2)
        states = [_guild(gold=50), returning, paid, dict(paid, mode=1)]
        turns = [
            dict(turn=i, actor="model", before=a, after=b)
            for i, (a, b) in enumerate(zip(states, states[1:], strict=False))
        ]
        return judge.judge_success(turns, judge.load_goal("desolate_mine"), forced_stop=False)

    assert judge_wages(90, 90)["verdict"] == "failed"  # loot alone
    assert judge_wages(2, 22)["verdict"] == "passed"  # bought supplies first
    assert judge_wages(None, 100)["verdict"] == "failed"


def test_alternate_endings_require_explicit_watches_and_all_named_quests():
    goal = judge.load_goal("desolate_mine")
    ending = goal["success"]["gates"][-1]
    ending["any_stages"]["00024298"] = [20, 22]
    gate = judge.validate_success(goal)[-1]
    assert not judge._gate_holds(gate, _guild(stages=[100], gold=82), {"0000000F": 2})
    ending["any_stages"]["00001234"] = [100]
    with pytest.raises(ValueError, match="watch list"):
        judge.validate_success(goal)
