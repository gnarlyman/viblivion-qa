"""Sleep discovery fixtures reproduce the physical flow in L5_terra_39 turns 90–103."""

from __future__ import annotations

import pytest

from vibqa.play.discovery import _sleep


def _level_option(index, attribute, bonus, *, selected=False):
    return {"i": index, "attribute": attribute, "bonus": bonus, "selected": selected}


@pytest.fixture
def sleep_trace():
    ref, cell = "00132A91", "00037868"
    activate = ["0 key_down 0x39", "3 key_up 0x39"]
    turns = []
    obs = {
        "seq": 86, "frame": 2239, "mode": 1, "top_menu": 0, "fade_lock": 0, "cell_id": cell,
        "pos": [5, 10, 20], "target": {"ref": ref, "form_type": 32}, "crime_warning": False,
    }

    def physical(kind, events=(), delivered=None, *, actor="skill", stop="completed", **change):
        nonlocal obs
        seq = obs["seq"]
        before = obs
        action = {"type": "skill_step", "kind": kind} if actor == "skill" else {"type": kind}
        result = {"frames_run": 10, "delivered": delivered or {}, "stop_reason": stop}
        obs = {**before, **result, **change, "seq": seq + 1, "frame": before["frame"] + 11}
        compiled = "\n".join([f"turn {seq}", "frames 10", "stop_on_target 0", *events, "end", ""])
        turns.append({
            "turn": len(turns), "seq": seq, "actor": actor,
            "phase": "menu_select" if actor == "skill" else "play", "action": action,
            "before": before, "after": obs, "compiled": compiled, "result": result,
        })

    def selection(model_turn, first, kind, option, options):
        turns.append({
            "turn": len(turns), "seq": None, "model_turn": model_turn, "actor": "model", "phase": "play",
            "action": {"type": "menu_select", "option": option}, "before": turns[first]["before"],
            "after": obs, "result": {"skill_turns": [first, len(turns) - 1], "stop_reason": "clicked"},
            "model_obs": {"menu": {"kind": kind, "options": options}},
        })

    def click(moves, **change):
        events = [f"{i} mouse_move {dx} {dy}" for i, (dx, dy) in enumerate(moves)]
        events += [f"{len(moves) + 2} mouse_button 0 down", f"{len(moves) + 5} mouse_button 0 up"]
        physical("click", events, {
            "mouse_dx": sum(dx for dx, _ in moves), "mouse_dy": sum(dy for _, dy in moves),
            "btn_down": 1, "btn_up": 1,
        }, **change)

    physical("activate", activate, {"key_down": 1, "forced_release": 1}, actor="model",
             stop="menu_opened", mode=2, top_menu=1012)
    turns[0].update(model_turn=5, model_obs={"target": {"ref": ref, "type": "FURN", "crime_warning": False}})
    physical("resolve_cursor", ["0 mouse_move 1 1"], {"mouse_dx": 1, "mouse_dy": 1})
    click([(21, 73)])
    selection(6, 1, "sleep_wait", 0, [{"i": 0, "label": "Rest"}])
    physical("wait", actor="model", stop="menu_closed", mode=3, top_menu=1027, fade_lock=1)
    physical("settle_level_menu", mode=2, fade_lock=0)

    choices = [(1, "Intelligence", 4), (4, "Speed", 5), (5, "Endurance", 4)]
    movements = [[(-61, -14), (-61, -13)], [(0, 100)], [(0, 34)]]
    for index, moves in enumerate(movements):
        click(moves)
        options = [_level_option(*row, selected=j < index) for j, row in enumerate(choices)]
        first = 5 if index == 0 else len(turns) - 1
        selection(8 + index, first, "level_up", choices[index][0], options)

    click([(78, 18), (78, 18), (79, 18), (78, 18)], stop="menu_closed", mode=1, top_menu=0, fade_lock=1)
    selected = [_level_option(i, name, gain, selected=True) for i, (_, name, gain) in enumerate(choices)]
    selection(11, len(turns) - 1, "level_up", 3, [*selected, {"i": 3, "label": "Exit"}])
    return turns, {"target": ref, "source": cell, "inputs": activate, "label": "Bedroll"}


def test_sleep_recovers_the_observed_level_up_and_replay_inputs(sleep_trace):
    turns, case = sleep_trace
    detected = _sleep(turns, 0, case)
    assert detected == {
        **case, "kind": "level_up", "gains": {"Intelligence": 4, "Speed": 5, "Endurance": 4},
        "turn": 12, "seq": 94, "model_turn": 11,
        "inputs": [
            *case["inputs"], "58 mouse_move 1 1", "65 mouse_move 21 73",
            "68 mouse_button 0 down", "71 mouse_button 0 up",
            "360 mouse_move -61 -14", "361 mouse_move -61 -13", "364 mouse_button 0 down",
            "367 mouse_button 0 up", "405 mouse_move 0 100", "408 mouse_button 0 down",
            "411 mouse_button 0 up", "450 mouse_move 0 34", "453 mouse_button 0 down",
            "456 mouse_button 0 up", "495 mouse_move 78 18", "496 mouse_move 78 18", "497 mouse_move 79 18",
            "498 mouse_move 78 18", "501 mouse_button 0 down", "504 mouse_button 0 up",
        ],
    }


@pytest.mark.parametrize(
    "fault",
    ["raw_crime", "visible_crime", "duplicate_choice", "wrong_total", "movement", "interrupted_menu",
     "cursor_input", "settle_input"],
)
def test_sleep_rejects_unsafe_or_unproven_flows(sleep_trace, fault):
    turns, case = sleep_trace
    if fault == "raw_crime":
        turns[0]["before"]["crime_warning"] = True
    elif fault == "visible_crime":
        turns[0]["model_obs"]["target"]["crime_warning"] = True
    elif fault == "duplicate_choice":
        turns[9]["action"]["option"] = 1
    elif fault == "wrong_total":
        turns[13]["model_obs"]["menu"]["options"][2]["attribute"] = "Strength"
    elif fault == "movement":
        # Keep the observed and result deliveries in agreement, but contradict the compiled click.
        turns[6]["result"]["delivered"]["mouse_dx"] = -121
    elif fault in ("cursor_input", "settle_input"):
        turns[1 if fault == "cursor_input" else 5]["result"]["delivered"]["key_down"] = 1
    else:
        turns[6]["before"]["top_menu"] = 1009
    assert _sleep(turns, 0, case) is None
