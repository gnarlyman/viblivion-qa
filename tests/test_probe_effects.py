"""Real input formats, effect-specific failing controls and canonical replay scripts."""

import hashlib
from pathlib import Path

import pytest

from vibqa import probe_effects, probes
from vibqa.compare.ess_diff import ATTRIBUTE_NAMES, SKILL_NAMES
from vibqa.compare.state_diff import StateSample

BASE = {
    "source": "00010000",
    "target": "00022000",
    "save_sha256": hashlib.sha256(b"before").hexdigest(),
    "position": [10, 20, 30],
    "inputs": ["0 key_down 0x39", "3 key_up 0x39"],
}


def _spec(kind, control=False):
    case = {**BASE, "kind": kind}
    if kind == "keyed_door":
        case.update(
            key_id="00000132", destination="00012345",
            inputs=[*BASE["inputs"], "120 mouse_move 0 18",
                    "123 mouse_button 0 down", "126 mouse_button 0 up"],
        )
    if kind == "level_up":
        inputs = list(BASE["inputs"])
        for offset in (65, 300, 340, 380, 420):
            inputs.extend([f"{offset} mouse_button 0 down", f"{offset + 3} mouse_button 0 up"])
        case.update(inputs=inputs, from_level=2, attributes=dict.fromkeys(ATTRIBUTE_NAMES, 40),
                    gains={"Intelligence": 4, "Speed": 5, "Endurance": 4})
    if kind == "inventory":
        case.update(
            changes={"0000004F": 1},
            inputs=[*BASE["inputs"], "65 mouse_move -3 1", "67 mouse_button 0 down", "70 mouse_button 0 up"],
        )
    if kind == "journal_update":
        case.update(
            quest="0000004F", stage=20, entry=0,
            inputs=[*BASE["inputs"], "65 mouse_move -3 1", "67 mouse_button 0 down", "70 mouse_button 0 up"],
        )
    if kind == "skill_book":
        case.update(
            skill="Armorer", book_base="0000004F",
            inputs=[*BASE["inputs"], "65 mouse_move -3 1", "67 mouse_button 0 down", "70 mouse_button 0 up"],
        )
    if kind in ("dialogue", "greeting_reward"):
        case.update(speaker="A" * 387 + "=")
    if kind == "greeting_reward":
        case.update(changes={"0000000F": 1}, settled_frame=380)
    if kind == "combat":
        case["inputs"] = ["0 key_down 0x11", "2 mouse_button 0 down", "6 mouse_button 0 up", "8 key_up 0x11"]
    return probes.make_spec(case, control=control)


def _log(spec, shim):
    lines = [] if shim else ["IN frame=622 btn 0 up"]
    for event in probe_effects.timeline(spec):
        n, op, arg, *tail = event.split()
        prefix = f"IN f={n} rel={int(n) - 742} " if shim else f"IN frame={n} "
        if op.startswith("key"):
            key = f"{arg} sc=44" if shim else str(int(arg, 16))
            line = f"kbd dik={key} {op[4:]}"
        elif op == "mouse_move":
            line = f"mouse dx={arg} dy={tail[0]}"
        else:
            line = ("btn=0 sdl=1 " if shim else "btn 0 ") + tail[0]
        lines.append(prefix + line)
    if shim:
        lines.append(f"exit: events_delivered={len(lines)}/{len(lines)} post_quit_presents=0")
    return "\n".join(lines)


@pytest.mark.parametrize("kind", [k for k in probe_effects.KINDS if k not in ("training", "barter")])
@pytest.mark.parametrize("control", [False, True])
@pytest.mark.parametrize("shim", [False, True])
def test_each_engine_requires_the_expected_effect_and_every_input(tmp_path, monkeypatch, kind, control, shim):
    spec = _spec(kind, control)
    seed = tmp_path / "seed.ess"
    seed.write_bytes(b"before")
    log = tmp_path / "input.log"
    log.write_text(_log(spec, shim))
    snapshot = tmp_path / "probe_after.ess"
    snapshot.write_bytes(b"after")
    frame = 63 if shim else 805
    states = [
        StateSample(
            n,
            n - 742,
            2 if not control and kind != "combat" and 807 <= n < (875 if kind == "journal_update" else 860)
            else 1,
            BASE["source"],
            1,
            (10, 20, 30),
            (0, 0),
        )
        for n in range(780, 1450 if kind in ("level_up", "greeting_reward") else 1090)
    ]
    if kind == "level_up" and not control:
        for sample in states:
            if 1000 <= sample.frame <= 1230:
                sample.mode = 2
    if kind == "keyed_door" and not control:
        for sample in states:
            if 859 <= sample.frame <= 930:
                sample.mode = 2
            if sample.frame >= 950:
                sample.cell_id = spec["destination"]
    for shot in probes.schedule(spec)[0]:
        (tmp_path / f"{'vib' if shim else 'retail'}_f{shot:05d}.png").write_bytes(b"shot")
    observed = not control
    monkeypatch.setattr(
        probe_effects, "inventory_count",
        lambda p, _: int(observed != control if kind == "keyed_door"
                         else kind != "skill_book" and p == snapshot and observed),
    )

    def skill_snapshot(p):
        if kind == "level_up":
            gained = p == snapshot and observed
            return {
                "level": 2 + int(gained), "ready_to_level_up": not gained,
                "skill_advance_count": 0 if gained else 10,
                "attributes": {k: 40 + (spec["gains"].get(k, 0) if gained else 0) for k in ATTRIBUTE_NAMES},
            }
        ranks = dict.fromkeys(SKILL_NAMES, 5)
        gained = int(p == snapshot and observed)
        ranks["Armorer"] += gained
        credit = dict(dict.fromkeys(ATTRIBUTE_NAMES, 0), Endurance=gained)
        return {"level": 1, "skills": ranks, "attribute_skill_counts": [credit]}

    monkeypatch.setattr(probe_effects.advancement, "snapshot", skill_snapshot)
    monkeypatch.setattr(
        probe_effects.records, "snapshot",
        lambda p: {
            **dict.fromkeys(
                ("Skill Increases", "Books Read", "Skill Books Read"), int(p == snapshot and observed),
            ),
            "Items Stolen": 0, "Current Bounty": 0, "Largest Bounty": 0,
        },
    )
    monkeypatch.setattr(
        probe_effects.quest_log, "snapshot",
        lambda p, **kwargs: probe_effects.quest_log.SavedJournal(
            ((0x4F, 20, 0),) if p == snapshot and observed else (), 0,
        ),
    )
    monkeypatch.setattr(probe_effects, "actor_dead", lambda p, k: p == snapshot and observed)
    monkeypatch.setattr(
        probe_effects, "dialogue_visible",
        lambda p, s: observed and p.stem[-5:] in ("00880", "00935", "00995"),
    )

    def passes():
        return probes.evaluate(
            spec, states, shim=shim, input_log=log, trigger_frame=frame, seed=seed, output=tmp_path
        )["passed"]

    assert passes()
    if kind == "greeting_reward":
        from vibqa.compare.orchestrator import _probe_gate

        evidence = probes.evaluate(
            spec, states, shim=shim, input_log=log, trigger_frame=frame, seed=seed, output=tmp_path,
        )
        assert _probe_gate(evidence, evidence, expected_kind=kind)[0]["passed"]
        for bad in ({"gold_after": 50}, {"returned_to_game": False}, {"snapshot_sha256": None},
                    {"speaker_shots": [880, 880]}, {"activate_delivered": control}):
            assert not _probe_gate(evidence, {**evidence, **bad}, expected_kind=kind)[0]["passed"]
        item = states.pop(318)
        assert not passes()
        states.insert(318, item)
        item.mode = 2
        assert not passes()  # a later menu cannot substitute for automatic closure
        item.mode = 1
        # Retail and the shim both showed 5 -> 2 -> 4 -> 1 during a paid greeting.
        by_frame = {s.frame: s for s in states}
        by_frame[806].mode = 5
        for n in range(860, 904):
            by_frame[n].mode = 4
        assert passes() is (not control)
        for n, mode in [(825, 5), (870, 1), (960, 4), (960, 5), (960, 3)]:
            old, by_frame[n].mode = by_frame[n].mode, mode
            assert not passes()
            by_frame[n].mode = old
        by_frame[806].mode = 1
        for n in range(860, 904):
            by_frame[n].mode = 1
        spec["changes"]["0000000F"] = 2
        if not control:
            assert not passes()
        spec["changes"]["0000000F"] = 1
        assert passes()
    if kind == "combat":
        removed = states.pop(30)
        assert not passes()  # a valid final save cannot replace missing combat telemetry
        states.insert(30, removed)
    observed = control
    assert not passes()
    observed = not control
    log.write_text(_log({**spec, "control": not control}, shim))
    assert not passes()
    log.write_text(_log(spec, shim))
    if kind not in ("dialogue", "keyed_door"):
        snapshot.write_bytes(seed.read_bytes())
        assert not passes()
        snapshot.unlink()
        assert not passes()
    else:
        states[30].cell_id = "00000009"
        assert not passes()


def test_auto_greeting_schedule_omits_activation_but_keeps_quicksave():
    spec = _spec("greeting_reward")
    probes._validate(spec)
    shots, end = probes.schedule(spec)
    control = _spec("greeting_reward", True)
    assert probes.schedule(control) == (shots, end)
    assert probe_effects.timeline(control) == probe_effects.timeline(spec)[2:]
    snap = int(probe_effects.timeline(control)[0].split()[0])
    assert spec["action_frame"] + 380 < shots[-1] < snap < end
    for bad in ({"settled_frame": 4801}, {"settled_frame": True}, {"changes": {"0000000F": -1}},
                {"changes": {"00000001": 1}}, {"changes": {"0000000F": True}}, {"speaker": ""},
                {"inputs": [*spec["inputs"], "100 mouse_button 0 down"]}):
        with pytest.raises(ValueError):
            probes._validate({**spec, **bad})


@pytest.mark.parametrize("shim", [False, True])
def test_effect_is_timed_from_actual_poll_within_delivery_tolerance(tmp_path, shim):
    spec = _spec("dialogue")
    frame = 63 if shim else 805
    log = tmp_path / "input.log"
    text = _log(spec, shim)
    log.write_text(text.replace("rel=63", "rel=64") if shim else text.replace("frame=805", "frame=806"))
    assert probe_effects.delivery_frame(spec, log, shim, frame) == frame + 1
    log.write_text(text.replace("rel=63", "rel=66") if shim else text.replace("frame=805", "frame=808"))
    assert probe_effects.delivery_frame(spec, log, shim, frame) is None


def test_combat_control_keeps_movement_and_removes_only_button_input():
    positive = probe_effects.timeline(_spec("combat"))
    negative = probe_effects.timeline(_spec("combat", True))
    assert negative == [line for line in positive if "mouse_button" not in line]
    assert "805 key_down 0x11" in negative and "813 key_up 0x11" in negative
    assert len([line for line in negative if "0x3F" in line]) == 2


def test_long_combat_script_roundtrip_and_untrusted_events(tmp_path: Path):
    name = "s_probe_combat_test"
    spec = _spec("combat")
    spec["inputs"] = [
        *(f"{i} mouse_move 1 3" for i in range(100)),
        "101 mouse_button 0 down",
        "111 mouse_button 0 up",
    ]
    body = probes.script(spec)
    assert max(map(len, body.splitlines())) < 1024
    fixture = probes.fixture_path(tmp_path, spec)
    fixture.parent.mkdir()
    fixture.write_bytes(b"before")
    path = tmp_path / "scripts" / f"{name}.txt"
    path.parent.mkdir()
    path.write_text(body)
    assert probes.read_probe(tmp_path, name) == spec
    for bad in ["0 key_down 0x29", "0 text forbidden", "0 mouse_button 0 down\n1 wait", "600 key_up 0x11"]:
        with pytest.raises(ValueError):
            probes.script({**spec, "inputs": [bad, *spec["inputs"]]})


def test_dialogue_control_distinguishes_late_unrelated_menu_from_speaker(tmp_path, monkeypatch):
    spec = _spec("dialogue", True)
    stream = [
        (n, StateSample(n, n, 1 if n < 930 else 2, BASE["source"], 1, (10, 20, 30), (0, 0)))
        for n in range(805, 1100)
    ]
    for shot in probes.schedule(spec)[0]:
        (tmp_path / f"retail_f{shot:05d}.png").write_bytes(b"popup")
    visible = False
    monkeypatch.setattr(probe_effects, "dialogue_visible", lambda p, s: visible and "00935" in p.name)

    def check():
        return probe_effects.verify(spec, stream, 805, seed=tmp_path, output=tmp_path, shim=False)

    assert check()["passed"]
    for _, s in stream[50:65]:
        s.mode = 3  # An animation started before the popup reached menu mode.
    assert check()["passed"]
    visible = True
    assert not check()["passed"]
    visible = False
    stream[20][1].mode = 2
    assert not check()["passed"]
