"""Paired Retail scripts must preserve setup, release timing and named frames."""

import pytest

from tools.motion_lab.controls import BRIDGE, MOUNT, PHASES, WATER, mount_script, script

TEMPLATE = """1796 text player.SetPos X 6200
1862 text player.SetPos Y 63424
1932 text player.SetPos Z 1030
1998 text player.SetAngle Z 270
2070 text player.SetAngle X 4
2132 text unexpected
"""


@pytest.mark.parametrize("fixture", [*WATER, *BRIDGE])
def test_matched_setup(fixture):
    raw, shots = script(TEMPLATE, fixture)
    assert len(shots) == len(set(shots)) == raw.count(b"# shot:") == 28
    assert b"unexpected" not in raw
    assert (b"SetPos Y 65500" in raw) == (fixture in WATER)
    assert (b"key_down 0x12" in raw) == fixture.endswith("jump")
    if fixture in ("gait", "pov_gait"):
        assert b"2418 key_down 0x2A" in raw and b"2454 key_up 0x2A" in raw
        if fixture == "pov_gait":
            assert b"ToggleFirstPerson" not in raw
            assert b"2270 key_down 0x13" in raw and b"2274 key_up 0x13" in raw
        else:
            assert b"2132 text ToggleFirstPerson 0" in raw
        assert {2418, 2424, 2454, 2460} <= set(shots)
    if fixture == "blend":
        assert raw.count(b"key_down 0x11") == raw.count(b"key_up 0x11") == 8
    if fixture.startswith("pov_orbit_exit_"):
        assert b"2270 key_down 0x13\n2274 key_up 0x13" in raw
    if fixture.removeprefix("pov_").startswith("orbit_exit_"):
        assert b"2400 key_down 0x13" in raw and b"2457 key_up 0x13" in raw
        assert {2399, 2456, 2457, 2458, 2510} <= set(shots)
        pulse = {"walk": b"9 0", "pitch": b"0 9", "limit": b"0 48", "up": b"0 -48"}[fixture.split("_")[-1]]
        assert b"2457 mouse_move " + pulse + b"\n" in raw
    if fixture in ("float", "idle_jump", "deep_jump", "high_jump"):
        assert b"key_down 0x11" not in raw


def test_reject_missing_placement():
    with pytest.raises(ValueError):
        script(TEMPLATE.replace("6200", "0"), "dive")


@pytest.mark.parametrize("name", PHASES)
def test_phase_moves_only_jump(name):
    base, advance = PHASES[name]
    original, shots = script(TEMPLATE, base)
    shifted, frames = script(TEMPLATE, name)
    assert frames == shots
    expected = []
    for line in original.splitlines():
        if line.startswith(b"#"):
            continue
        if line.endswith(b" 0x12"):
            t, event = line.split(b" ", 1)
            line = str(int(t) - advance).encode() + b" " + event
        expected.append(line)
    assert [line for line in shifted.splitlines() if not line.startswith(b"#")] == expected


@pytest.mark.parametrize("fixture", MOUNT)
def test_mount_control(fixture):
    raw, shots = mount_script(TEMPLATE, fixture)
    assert len(set(shots)) == len(shots) == 28
    assert b"clipboard" not in raw and b"3096 face 0004E28F" in raw
    assert b"3100 key_down 0x39" in raw
    assert b"3240 key_down 0x11" in raw and b"3312 key_up 0x11" in raw
    assert (b"key_down 0x12" in raw) == (fixture == "jump")
    assert (b"key_down 0x2A" in raw) == (fixture in ("gallop", "gait"))
    if fixture == "gait":
        assert b"3258 key_down 0x2A" in raw and b"3294 key_up 0x2A" in raw
        assert {3258, 3264, 3294, 3300} <= set(shots)
    assert (b"key_down 0x1E" in raw) == (fixture == "steer")


def test_burst_repeats_exact_running_route():
    raw, shots = script(TEMPLATE, "burst")
    source, _ = script(TEMPLATE, "eight_run")
    assert shots == list(range(2399, 2427))
    assert [x for x in raw.splitlines() if x[:1].isdigit()] == [
        x for x in source.splitlines() if x[:1].isdigit()
    ]


@pytest.mark.parametrize("fixture", ["reverse", "pov_reverse", "arc_reverse"])
def test_turn_reversal(fixture):
    raw, frames = script(TEMPLATE, fixture)
    assert frames == list(range(2428, 2456))
    assert raw.count(b"mouse_move 12 0") == raw.count(b"mouse_move -12 0") == 36
    assert b"2435 mouse_move 12 0" in raw and b"2436 mouse_move -12 0" in raw
    assert (b"2400 key_down 0x11" in raw) == (fixture == "arc_reverse")
    assert (b"2270 key_down 0x13" in raw) == (fixture == "pov_reverse")
