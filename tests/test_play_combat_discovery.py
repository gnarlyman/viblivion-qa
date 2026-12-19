from copy import deepcopy

import pytest

from vibqa.play.combat_discovery import combat


def fight():
    ref = "0x00159832"
    original = {
        "mode": 1,
        "top_menu": 0,
        "fade_lock": 0,
        "cell_id": "0x00022FF6",
        "pos": [11, 22, 33],
        "target": {"ref": ref, "form_type": 36},
        "valid": dict.fromkeys(("player", "cell", "im", "target"), True),
        "nearby_ok": 1,
        "nearby": [{"ref": ref, "hp": 4.0, "dead": 0, "hostile": 1}],
        "frame": 0,
        "seq": 0,
    }
    rows = []

    def add(phase, kind, script="", *, delivered=None, hp=4.0, dead=0):
        before = deepcopy(rows[-1]["after"] if rows else original)
        seq = len(rows)
        after = deepcopy(before)
        after.update(frame=before["frame"] + 11, seq=seq + 1, frames_run=10, delivered=delivered or {})
        after["nearby"][0].update(hp=hp, dead=dead)
        rows.append(
            {
                "turn": seq,
                "seq": seq,
                "phase": phase,
                "actor": "skill",
                "action": {"type": "skill_step", "kind": kind},
                "compiled": f"turn {seq}\nframes 10\nstop_on_target 0\n{script}end\n",
                "result": {"delivered": after["delivered"], "frames_run": 10},
                "before": before,
                "after": after,
            }
        )

    add("checkpoint", "save")
    add("checkpoint", "wait")
    add(
        "go_to",
        "walk",
        "1 mouse_move 3 -4\n0 key_down 0x11\n9 key_up 0x11\n",
        delivered={"key_down": 1, "key_up": 1, "mouse_dx": 3, "mouse_dy": -4},
    )
    add(
        "attack",
        "swing",
        "1 mouse_button 0 down\n8 mouse_button 0 up\n",
        delivered={"btn_down": 1, "btn_up": 1},
        hp=-0.5,
        dead=1,
    )
    add("attack", "settle", hp=-0.5, dead=1)
    rows.append(
        {
            "turn": 5,
            "seq": None,
            "actor": "model",
            "phase": "play",
            "action": {"type": "attack", "ref": ref},
            "result": {"skill_turns": [3, 4]},
            "model_turn": 8,
            "model_obs": {"nearby": [{"ref": ref, "name": "Rat"}]},
        }
    )
    return rows


def test_combat_delivers_sorted_input_and_verifies_death():
    assert combat(fight(), 0, 1) == {
        "kind": "combat",
        "source": "00022FF6",
        "target": "00159832",
        "position": [11, 22, 33],
        "label": "Rat",
        "turn": 3,
        "seq": 3,
        "model_turn": 8,
        "inputs": [
            "0 key_down 0x11",
            "1 mouse_move 3 -4",
            "9 key_up 0x11",
            "12 mouse_button 0 down",
            "19 mouse_button 0 up",
        ],
        "death_hp": -0.5,
        "duration_frames": 22,
    }


@pytest.mark.parametrize(
    "corruption", ["wrong_key", "forced_release", "missing_click", "recovered", "ambient", "cell", "summary"]
)
def test_combat_rejects_ineligible_fights(corruption):
    rows = fight()
    if corruption == "wrong_key":
        rows[2]["compiled"] = rows[2]["compiled"].replace("0x11", "0x39")
    if corruption == "forced_release":
        rows[2]["after"]["delivered"]["forced_release"] = 1
    if corruption == "missing_click":
        rows[3]["after"]["delivered"]["btn_down"] = 0
    if corruption == "recovered":
        rows[4]["after"]["nearby"][0]["dead"] = 0
    if corruption == "ambient":
        rows[2]["after"]["nearby"][0]["hp"] = rows[3]["before"]["nearby"][0]["hp"] = 3.0
    if corruption == "cell":
        rows[3]["after"]["cell_id"] = "0x00022FF7"
    if corruption == "summary":
        rows[5]["result"]["skill_turns"] = [4, 4]

    assert combat(rows, 0, 1) is None
