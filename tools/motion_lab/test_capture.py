"""Tests for timeline generation. No game, filesystem or network access."""

import pytest

from tools.motion_lab import capture as lab


@pytest.mark.parametrize("fps", [30, 60, 120, 144, 240])
def test_render_cadence(fps):
    samples = lab.commands("yaw", fps, fps)
    assert [i for i, _ in samples] == list(range(fps))
    assert {cmd for _, cmd in samples} == {f"mouse_move {720 // fps} 0"}


def test_controls():
    assert lab.commands("riding_jump", 144, 120) == [
        (0, "key_down 0x11"),
        (72, "key_down 0x12"),
        (82, "key_up 0x12"),
        (144, "key_up 0x11"),
    ]
    assert lab.commands("sparse", 6, 120) == [(i, "mouse_move 12 0") for i in (1, 3, 5)]
    assert len(lab.commands("quantized", 120, 120)) == 90
    assert lab.commands("reverse", 2, 120) == [(0, "mouse_move 6 0"), (1, "mouse_move -6 0")]
    assert lab.commands("still", 5, 60) == []
    assert lab.commands("leap", 60, 60) == [
        (0, "key_down 0x11"),
        (0, "key_down 0x12"),
        (5, "key_up 0x12"),
        (60, "key_up 0x11"),
    ]


@pytest.mark.parametrize("action", ["gait", "crouch", "always", "opposed", "auto", "dismount", "riding_jump"])
@pytest.mark.parametrize("fps", [30, 60, 120, 144, 240])
def test_state_changes_release_all_keys(action, fps):
    n = round(1.2 * fps)
    pressed = set()
    last = 0
    for i, cmd in lab.commands(action, n, fps):
        assert last <= i <= n
        last = i
        event, key = cmd.split()
        if event == "key_down":
            assert key not in pressed
            pressed.add(key)
        else:
            assert event == "key_up"
            pressed.remove(key)
    assert not pressed


def test_dispatch_between_existing_actions(monkeypatch):
    script = "3 text foo\n4 key_down 0x1E\n6 key_up 0x1E\n9 text done\n"
    monkeypatch.setattr(lab, "RAW", lambda text, **_kw: text)
    monkeypatch.setattr(lab, "cases", {"probe": {"action": "yaw"}})
    assert lab.dispatch(script, scenario_name="other", shim_fps=120) == script
    assert lab.dispatch(script, scenario_name="probe", shim_fps=120) == (
        "3 text foo\n4 mouse_move 6 0\n5 mouse_move 6 0\n9 text done\n"
    )


@pytest.mark.parametrize("fps", [20, 24, 30, 60, 120, 144, 240])
@pytest.mark.parametrize(
    "case,tail",
    [
        (dict(action="yaw"), 0.25),
        (dict(action="run_turn", fixture="flat_turn"), 0.5),
        (dict(action="pad_flat"), 0.5),
    ],
)
def test_full_frame_range(monkeypatch, fps, case, tail):
    def original(*args, **kw):
        return [("General", "sHarnessShots", "test")], {"HarnessShot_10.png": 600, "HarnessShot_11.png": 660}

    monkeypatch.setattr(lab, "OVERRIDES", original)
    monkeypatch.setattr(lab, "cases", {"probe": case})
    info = {}
    opts, times = lab.captures({"name": "probe"}, shim_fps=fps, shots_report=info, shim_full_shots=True)
    assert len(opts[0][2]) < 256
    assert list(times.values()) == list(range(fps * 10 - round(0.15 * fps), fps * 11 + round(tail * fps) + 1))
    assert len(times) == len(info["shim_full_list"].split(","))
    assert [round(float(t) * fps) for t in info["shim_full_list"].split(",")] == list(times.values())
    with pytest.raises(ValueError):
        lab.captures({"name": "probe"}, shim_fps=fps, shots_report=info, shim_full_shots=False)


@pytest.mark.parametrize("fps", [30, 60, 120, 144, 240])
def test_mixed_movement(fps):
    for name, gait in [
        ("run_turn", "run"),
        ("back_turn", "back"),
        ("diagonal_turn", "diag"),
        ("strafe_right_turn", "right"),
    ]:
        events = lab.commands(name, fps, fps)
        assert [e for e in events if "key_" in e[1]] == lab.commands(gait, fps, fps)
        assert [e for e in events if "mouse_move" in e[1]] == lab.commands("yaw", fps, fps)


def test_alternating_step_metric(monkeypatch):
    monkeypatch.setenv("VIBQA_HOME", ".")
    from tools.motion_lab.pair import alternation

    assert alternation([2, 2, 2, 2]) == 0.0
    assert alternation([0, 2, 0, 2]) == 2.0
    assert alternation([2, 0, 2, 0]) == 2.0
    assert alternation([1, 2, 3, 4, 5]) == 0.0


def test_release_comparison(tmp_path, monkeypatch):
    import json

    monkeypatch.setenv("VIBQA_HOME", str(tmp_path))
    from tools.motion_lab import pair

    monkeypatch.setattr(pair, "HOME", tmp_path)
    (tmp_path / "motion").mkdir()
    for i in (1, 2):
        d = tmp_path / f"artifacts/vib_run_{i}"
        d.mkdir(parents=True)
        manifest = {"harness_shots_encoding": {"motion": {"action": "yaw"}}, "harness_overrides": {}}
        (d / "manifest.json").write_text(json.dumps(manifest))
        (d / "shim.log").write_text(f"IN f={i + 100} rel=3 mouse dx=6 dy=0\n")
        summary = dict(
            name="yaw",
            fps=120,
            present_mode=2,
            queue_depth=2,
            start_label=1,
            end_label=10,
            missing_flow=0,
            repeated_luma_pairs=0,
        )
        frames = [dict(label=t, flow=[1.0 + (t >= 6), 0.0]) for t in range(12)]
        (tmp_path / f"motion/{i}.json").write_text(json.dumps(dict(summary=summary, frames=frames)))
    matched = pair.image_pair(1, 2)
    assert matched["different"] is None
    assert matched["after"]["peak_end_frame"] == 6
    assert matched["after"]["peak_screen_step_change_px"] == 1
    (d / "shim.log").write_text("IN f=102 rel=4 mouse dx=6 dy=0\n")
    with pytest.raises(ValueError, match="Mismatched events"):
        pair.image_pair(1, 2)
    (d / "shim.log").write_text("")
    with pytest.raises(ValueError, match="No recorded input"):
        pair.image_pair(1, 2)


@pytest.mark.parametrize("fps", [30, 60, 120, 144, 240])
@pytest.mark.parametrize(
    ("action", "counts"),
    [
        ("orbit_hold", (120, 0)),
        ("orbit_left", (-120, 0)),
        ("orbit_pitch", (0, 60)),
        ("orbit_back", (360, 0)),
        ("orbit_walk", (120, 0)),
    ],
)
def test_orbit_counts_and_timing(fps, action, counts):
    n = round(1.2 * fps)
    events = lab.commands(action, n, fps)
    assert events == sorted(events)
    assert (0, "key_down 0x13") in events
    assert (round(0.95 * fps), "key_up 0x13") in events
    if action == "orbit_walk":
        assert (0, "key_down 0x11") in events
        assert (n, "key_up 0x11") in events
    mouse = [(i, cmd) for i, cmd in events if "mouse_move" in cmd]
    assert all(0.5 * fps < t < 0.95 * fps for t, _ in mouse)
    assert tuple(sum(int(cmd.split()[a]) for _, cmd in mouse) for a in (1, 2)) == counts


@pytest.mark.parametrize("view", ["fp", "tp"])
def test_orbit_measurement(view):
    import numpy as np

    from tools.motion_lab.orbit import measure

    fps = 120
    n = 200
    fields = "keys frame vanity third mode dx dy r00 r10 r01 r11 r21 cx cy cz x y yaw dt".split()
    a = np.zeros(n, dtype=[(name, "f8") for name in fields])
    a["frame"] = np.arange(n)
    a["dt"] = 1.0 / fps
    a["third"] = view == "tp"
    a["mode"] = 5
    a["keys"][10:124] = 128
    a["vanity"][71:124] = 1
    a["dx"][85:115] = 4
    case = dict(mode=5, action="orbit_hold", view=view)
    angle = np.radians(175 + np.cumsum(a["dx"]) * 0.5)
    a["r01"], a["r11"] = np.sin(angle), np.cos(angle)
    a["r10"], a["r00"] = -a["r01"], a["r11"]
    m = measure(a, fps, case)
    assert m["angle_deg"] == pytest.approx(60)
    assert m["delay_frames"] == m["wrong_way"] == 0
    assert m["worst_gain_error"] < 1e-6
    a["third"][125] = view != "tp"
    with pytest.raises(ValueError, match="perspective"):
        measure(a, fps, case)
    a["third"][125] = view == "tp"
    a["r01"], a["r11"] = np.sin(np.roll(angle, 1)), np.cos(np.roll(angle, 1))
    a["r10"], a["r00"] = -a["r01"], a["r11"]
    assert measure(a, fps, case)["delay_frames"] == 1
    a["dx"][90] = 0
    with pytest.raises(ValueError, match="displacement"):
        measure(a, fps, case)
    a["vanity"][71:124] = 0
    with pytest.raises(ValueError, match="single manual"):
        measure(a, fps, case)


@pytest.mark.parametrize("pattern", ["90,180", "80,240"])
def test_variable_turn(pattern):
    rates = lab.jitter_cycle(dict(shim_jitter=pattern, shim_fps=120))
    for offset in (4788, 4789):
        events = lab.commands("arc", 144, 120)
        adjusted = lab.jitter_turn(events, offset, rates)
        assert [e for e in events if "key_" in e[1]] == [e for e in adjusted if "key_" in e[1]]
        counts = [int(cmd.split()[1]) for _, cmd in adjusted if cmd.startswith("mouse_move")]
        assert sum(counts) == 864
        assert counts[0] != counts[1]
        assert all(x * rates[(offset + i - 1) % 2] == 720 for i, x in enumerate(counts))
    with pytest.raises(ValueError, match="steady"):
        lab.jitter_turn(lab.commands("reverse", 144, 120), 4788, rates)
    with pytest.raises(ValueError, match="supported"):
        lab.jitter_cycle(dict(shim_jitter=pattern, shim_fps=144))


@pytest.mark.parametrize("fps", [30, 60, 120, 144, 240])
def test_repeated_blends(fps):
    events = lab.commands("blend", round(1.2 * fps), fps)
    assert len(events) == 16
    for (start, down), (end, up) in zip(events[::2], events[1::2], strict=True):
        assert (down, up) == ("key_down 0x11", "key_up 0x11")
        assert abs(end - start - 0.1 * fps) < 1
        assert 0 <= start < end < round(fps * 2.3)


def test_variable_shallow_run():
    events = lab.commands("shallow_run", 144, 120)
    adjusted = lab.jitter_turn(events, 4788, [80, 240], 240)
    assert [int(cmd.split()[1]) for _, cmd in adjusted if cmd.startswith("mouse_move")] == [1, 3] * 72
    with pytest.raises(ValueError, match="fractional"):
        lab.jitter_turn(events, 4788, [90, 180], 240)


@pytest.mark.parametrize("rates", [[90, 180], [80, 240]])
@pytest.mark.parametrize("action,key", [("arc_reverse", "0x11"), ("slide_reverse", "0x1E")])
def test_variable_reversal(rates, action, key):
    events = lab.commands(action, 144, 120)
    assert (0, f"key_down {key}") in events and (144, f"key_up {key}") in events
    for start in (4787, 4788):
        adjusted = lab.jitter_turn(events, start, rates, reverse=True)
        mouse = [(t, int(cmd.split()[1])) for t, cmd in adjusted if cmd.startswith("mouse_move")]
        assert len(mouse) == 144
        assert all(count * rates[(start + t - 1) % 2] == (720 if t < 72 else -720) for t, count in mouse)
        assert sum(c for t, c in mouse) == 0


@pytest.mark.parametrize("fps", [30, 60, 120, 144, 240])
@pytest.mark.parametrize("action", ["walk", "side", "pitch", "limit", "up", "yaw"])
def test_mouse_across_free_look_release(fps, action):
    events = lab.commands("orbit_exit_" + action, round(1.2 * fps), fps)
    release = round(0.95 * fps)
    assert (release, "key_up 0x13") in events
    mouse = [(i, int(x) + int(y)) for i, c in events if c.startswith("mouse_move") for _, x, y in [c.split()]]
    sign = -1 if action in ("side", "up") else 1
    assert mouse[-3:] == [
        (release - 1, 4 * sign),
        (release, 48 * sign if action in ("limit", "up") else 9 * sign),
        (release + 1, 5 * sign),
    ]
    assert sum(x for _, x in mouse[:-2]) == sign * (
        547 if action == "up" else 499 if action == "limit" else 64 if action == "pitch" else 124
    )


@pytest.mark.parametrize("times", [0, 1, 2])
def test_release_pulse_and_camera_return(times):
    import numpy as np

    from tools.motion_lab.coverage import orbit_notes
    from tools.motion_lab.orbit import exit_response

    fields = "keys dx dy yaw pitch r00 r10 r01 r11 r21 dt".split()
    a = np.zeros(63, dtype=[(name, "f8") for name in fields])
    a["dt"] = np.resize([1 / 80, 1 / 240], len(a))
    a["keys"][:2] = 128
    a["dx"][1:4] = [4, 9, 5]
    a["yaw"][2:] = 0.002 * 9 * times
    a["yaw"][3:] += 0.002 * 5
    remaining = np.clip(1 - 2 * np.cumsum(a["dt"][2:]), 0, 1)
    angle = a["yaw"].copy()
    angle[:2] = np.radians([60, 62])
    angle[2:] += angle[1] * remaining**2 * (3 - 2 * remaining)
    a["r01"], a["r11"] = np.sin(angle), np.cos(angle)
    a["r10"], a["r00"] = -a["r01"], a["r11"]

    def notes():
        m = exit_response(a, 2, len(a) - 1, "orbit_exit_yaw")
        return orbit_notes(dict(case="orbit_exit_yaw", delay_frames=0, wrong_way=0, exit=m))

    assert notes() == ([] if times == 1 else ["release input did not reach player once"])
    # A roll can leave the forward vector unchanged.
    a["r10"][2] *= -1
    a["r00"][2] *= -1
    assert "camera flipped on release" in notes()
    a["dx"][2] = 0
    with pytest.raises(ValueError, match="pulses"):
        notes()


def test_analyze_allows_missing_clock_mode_override_for_rc1(tmp_path, monkeypatch):
    import json
    import sys
    import types

    monkeypatch.setenv("VIBQA_HOME", str(tmp_path))
    monkeypatch.setitem(sys.modules, "cv2", types.SimpleNamespace(setNumThreads=lambda _n: None))
    from tools.motion_lab import analyze

    monkeypatch.setattr(analyze, "ROOT", tmp_path)
    monkeypatch.setattr(
        analyze,
        "images",
        lambda _d, info, _fps: [
            {"label": k, "time": k / 60, "flow": [1.0, 0.0, 20], "same_luma": False}
            for k in range(info["first_frame"], info["last_frame"] + 1)
        ],
    )
    run_dir = tmp_path / "artifacts/vib_run_1"
    run_dir.mkdir(parents=True)
    (run_dir / "RHI.log").write_text("command stream inline\npresent mode 0\n")
    manifest = {
        "scenario_name": "s_motion_fp_still_6",
        "headless_active": True,
        "clean_quit": True,
        "shim_fps": 60,
        "shots_captured": 5,
        "shots_expected": 5,
        "harness_shots_encoding": {
            "shim_full_list_applied": True,
            "shots": 5,
            "first_frame": 10,
            "last_frame": 14,
            "seed_start": 10 / 60,
            "seed_end": 14 / 60,
            "motion": {"action": "still", "fixture": "still", "view": "fp", "mode": 6},
        },
        "harness_overrides": {"Display:iRHIWorkerThreads": "0"},
    }
    (run_dir / "manifest.json").write_text(json.dumps(manifest))
    out = analyze.measure(1)
    assert out["run"] == 1
    manifest["harness_shots_encoding"]["motion"]["mode"] = 5
    (run_dir / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="Unverified capture settings"):
        analyze.measure(1)
    manifest["harness_overrides"]["HAVOK:iPhysicsClockMode"] = "5"
    (run_dir / "manifest.json").write_text(json.dumps(manifest))
    assert analyze.measure(1)["run"] == 1
