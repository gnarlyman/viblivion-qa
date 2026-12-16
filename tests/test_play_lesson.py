"""Paid training must be isolated in both delivered interactions and earned saves."""

from copy import deepcopy

import pytest

from vibqa.play import discovery as d
from vibqa.play import investigation


def _lesson(check_first):
    def view(top, gold):
        menu = dict(kind="training", text=["Your Gold: 238", "Cost: 140", "Block"],
                    options=[dict(i=0, label="Training"), dict(i=1, label="Exit")])
        if top == 1009:
            menu = dict(kind="dialogue", options=[dict(i=4, label="Training"), dict(i=5, label="Goodbye")])
        return dict(
            top_menu=top, mode=2 if top else 1, frame=1, cell_id="A", menu=menu,
            possessions=dict(items_complete=True, items=[dict(id=d._GOLD, count=gold)]),
        )

    turns = [dict(before=view(0, 238), after=view(1009, 238))]
    choices = [(4, 1028, 238)]
    if check_first:
        choices.extend([(1, 1009, 238), (4, 1028, 238)])
    for option, top, gold in [*choices, (0, 1009, 98), (5, 0, 98)]:
        start, end = turns[-1]["after"], view(top, gold)
        j = len(turns)
        turns.append(dict(
            before=start, after=end, actor="skill", phase="menu_select", action=dict(kind="click"), seq=j,
            compiled="turn 1\nframes 40\nstop_on_target 0\n0 mouse_button 0 down\n3 mouse_button 0 up\nend\n",
            result=dict(stop_reason="completed", delivered=dict(btn_down=1, btn_up=1)),
        ))
        turns.append(dict(
            before=start, after=end, actor="model", model_turn=j, result=dict(skill_turns=[j, j]),
            action=dict(type="menu_select", option=option),
        ))
    return turns


@pytest.mark.parametrize("check_first", [False, True])
def test_trainer_menus_must_justify_payment(monkeypatch, check_first):
    monkeypatch.setattr(d, "_physical_sample", lambda _: True)
    monkeypatch.setattr(d, "_sample_valid", lambda _: True)
    monkeypatch.setattr(d.v3, "menu_of", lambda obs, **kw: obs["menu"])
    case = dict(inputs=["0 key_down 0x39", "3 key_up 0x39"], source="00000001", target="00000002")
    turns = _lesson(check_first)
    result = d._training(turns, 0, case)
    assert result["skill"] == "Block" and result["cost"] == 140
    assert len(result["inputs"]) == (12 if check_first else 8)
    assert investigation._name(result).endswith("_block_140")
    assert d.effect_key(result) != d.effect_key(dict(result, cost=150))
    for i in range(1, len(turns), 2):
        bad = deepcopy(turns)
        bad[i]["result"]["delivered"]["btn_down"] = 0
        assert not d._training(bad, 0, case)
    turns[-3]["before"]["menu"]["text"].append("Blade")
    assert not d._training(turns, 0, case)
    turns[-3]["before"]["menu"]["text"] = ["Your Gold: 238", "Cost: 100", "Block"]
    assert not d._training(turns, 0, case)


def test_lesson_matches_both_saved_inventories_and_ranks(monkeypatch):
    ranks = dict.fromkeys(d.SKILL_NAMES, 14)
    start = dict(level=2, class_id="00023789", skills=ranks)
    end = dict(start, skills=dict(ranks, Block=15))
    money = {0: {d._GOLD: 238}, 1: {d._GOLD: 98}}
    monkeypatch.setattr(d, "inventory_counts", lambda key: money[key].copy())
    monkeypatch.setattr(d.advancement, "snapshot", lambda key: (start, end)[key])

    def verify():
        d._verify_lesson(0, 1, dict(skill="Block", cost=140), money[0])

    verify()
    money[1][d._GOLD] += 1
    with pytest.raises(ValueError):
        verify()
    money[1] = {d._GOLD: 98, "00000017": 1}
    with pytest.raises(ValueError):
        verify()
    del money[1]["00000017"]
    end["skills"]["Blade"] += 1
    with pytest.raises(ValueError):
        verify()
