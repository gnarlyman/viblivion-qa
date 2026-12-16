"""Verify NPC placement does not overwrite camera or input markers."""

from pathlib import Path

import pytest

from tools.motion_lab.terrain import ACTIONS, stage


@pytest.mark.parametrize("base", ["gate_turn", "gate_slide", "gate_pan"])
def test_extended_gate_setup(base):
    template = Path(__file__).with_name("bridge.txt").read_text()
    extended = base + "_long"
    assert stage(template, extended).splitlines()[1:] == stage(template, base).splitlines()[1:]
    assert ACTIONS[extended] == ACTIONS[base]


@pytest.mark.parametrize("setting", [name for name in ACTIONS if name.startswith("npc_")])
def test_npc_setup(setting):
    script = stage(Path(__file__).with_name("bridge.txt").read_text(), setting)
    events = [line.split(" ", 1) for line in script.splitlines() if line[:1].isdigit()]
    frames = [int(frame) for frame, _ in events]
    assert frames == sorted(frames)
    setup = [cmd for frame, cmd in events if 2165 <= int(frame) < 3023]
    assert sum(cmd.startswith("clipboard prid ") for cmd in setup) == 3
    assert setup.count("clipboard SetPos Z 1030") == 3
    assert setup.count("clipboard SetRestrained 1") == (3 if "_fixed_" in setting else 2)
    assert setup.count("key_up 0x1C") == 24
    assert "3023 clipboard ToggleFirstPerson 1" in script
    assert "3240 key_down 0x1E\n3312 key_up 0x1E" in script


def test_tree_storm_still_camera():
    bridge = Path(__file__).with_name("bridge.txt").read_text()
    script = stage(bridge, "tree_storm")
    assert ACTIONS["tree_storm"] == "still"
    assert "1127 clipboard cow BravilWorld 16 -9" in script
    assert "1815 clipboard player.SetPos X 66219.25" in script
    assert "2087 clipboard player.SetAngle X -15" in script
    # Storm and night come after placement; the weather-sync clear pins stay.
    assert "2165 clipboard fw 00038EF1 1" in script
    assert "2243 clipboard set gamehour to 22" in script
    assert script.count("text fw 00038EEE 1") == 2
    assert "3240 key_down 0x1E\n3312 key_up 0x1E" in script
    assert "coc " not in script
    canopy = stage(bridge, "tree_storm_canopy")
    assert "2087 clipboard player.SetAngle X -40" in canopy
    assert "2165 clipboard fw 00038EF1 1" in canopy
    assert "gamehour to 22" not in canopy


def test_surface_jump_uses_the_same_approach():
    bridge = Path(__file__).with_name("bridge.txt").read_text()
    rise = stage(bridge, "surface")
    jump = stage(bridge, "surface_jump")
    assert rise.splitlines()[1:] == jump.splitlines()[1:]
    assert ACTIONS["surface_jump"] == "riding_jump"
