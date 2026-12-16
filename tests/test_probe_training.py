"""A paid lesson changes one base skill and only the expected gold count."""

import pytest

from tests.test_probe_effects import BASE, _log
from vibqa import probe_effects, probes
from vibqa.compare.ess_diff import SKILL_NAMES
from vibqa.compare.state_diff import StateSample
from vibqa.play import records

CASE = {
    **BASE, "version": 2, "kind": "training", "action_frame": 805, "skill": "Block", "cost": 140,
    "tracked_items": ["0000004F"],
    "inputs": [*BASE["inputs"], "595 mouse_move -210 212", "600 mouse_button 0 down", "603 mouse_button 0 up",
               "755 mouse_move 216 -33", "760 mouse_button 0 down", "763 mouse_button 0 up",
               "945 mouse_move -177 34", "950 mouse_button 0 down", "953 mouse_button 0 up"],
}


@pytest.mark.parametrize("shim", [False, True])
@pytest.mark.parametrize("control", [False, True])
@pytest.mark.parametrize("extra_clicks", [[], [1080, 1240]])
def test_training_replay_checks_paid_skill_delta(tmp_path, monkeypatch, shim, control, extra_clicks):
    inputs = list(CASE["inputs"])
    for offset in extra_clicks:
        inputs.extend([f"{offset} mouse_button 0 down", f"{offset + 3} mouse_button 0 up"])
    spec = {**CASE, "control": control, "inputs": inputs}
    assert probes.script(spec)
    seed = tmp_path / "seed.ess"
    seed.write_bytes(b"before")
    after = tmp_path / "probe_after.ess"
    after.write_bytes(b"after")
    log = tmp_path / "input.log"
    log.write_text(_log(spec, shim))
    menu_end = 2080 if extra_clicks else 1780
    stream = [
        StateSample(n, n - 742, 2 if not control and 810 <= n < menu_end else 1,
                    BASE["source"], 1, (10, 20, 30), (0, 0))
        for n in range(780, 2360)
    ]
    before = {"level": 2, "class_id": "00012345", "skills": dict.fromkeys(SKILL_NAMES, 20)}
    paid = 0 if control else 140
    learned = 0 if control else 1
    saved = {**before, "skills": {**before["skills"], "Block": 20 + learned}}
    items_before = {"0000000F": 238, "0000004F": 6}
    items_after = {**items_before, "0000000F": 238 - paid}
    monkeypatch.setattr(probe_effects.advancement, "snapshot", lambda p: before if p == seed else saved)
    counters = {"Training Sessions": 4, "Skill Increases": 42}
    final = {name: count + learned for name, count in counters.items()}
    monkeypatch.setattr(records, "snapshot", lambda p: counters.copy() if p == seed else final.copy())
    monkeypatch.setattr(
        probe_effects, "inventory_counts", lambda p: dict(items_before if p == seed else items_after),
    )

    def check():
        return probes.evaluate(
            spec, stream, shim=shim, input_log=log, trigger_frame=63, seed=seed, output=tmp_path,
        )

    evidence = check()
    assert evidence["passed"], evidence
    assert probe_effects.training_measured(evidence)
    assert evidence["gold_after"] == 238 - paid
    assert evidence["inventory_changes"] == {"0000004F": 0}
    for name in counters:
        final[name] += 1
        assert not check()["passed"]
        final[name] -= 1
        value = final.pop(name)
        assert not check()["passed"]
        final[name] = value
    assert check()["passed"]

    for key, altered in (
        ("level", 3), ("class_id", "00012346"), ("class_id", None), ("skills", {}),
        ("skills", {**saved["skills"], "Block": 22}), ("skills", {**saved["skills"], "Blade": 21}),
    ):
        old, saved[key] = saved[key], altered
        assert not check()["passed"]
        saved[key] = old
    items_after["0000000F"] += 1
    assert not check()["passed"]
    items_after["0000000F"] -= 1
    items_after["0000004F"] -= 1
    assert not check()["passed"]
    items_after["0000004F"] += 1
    assert check()["passed"]
    items_after["0000005F"] = 1
    unexpected = check()
    assert not unexpected["passed"]
    assert unexpected["inventory_changes"] == {"0000004F": 0, "0000005F": 1}
    items_after.pop("0000005F")
    before_menu_click = evidence["first_post_frame"] + 597 + (742 if shim else 0)
    sample = next(s for s in stream if s.frame == before_menu_click)
    sample.mode = 2 if control else 1
    assert not check()["passed"]
    sample.mode = 1 if control else 2
    assert not probe_effects.training_measured({**evidence, "inventory_changes": {}})
    assert not probe_effects.training_measured({**evidence, "activate_delivered": control})
    log.write_text(_log({**spec, "control": not control}, shim))
    assert not check()["passed"]
    log.write_text(_log(spec, shim))
    after.write_bytes(seed.read_bytes())
    assert not check()["passed"]
    after.unlink()
    assert not check()["passed"]


@pytest.mark.parametrize("fields", [
    {"cost": True}, {"cost": 0}, {"skill": "unknown"}, {"tracked_items": ["0000000F"]},
    {"tracked_items": ["0000004F", "0000004F"]}, {"inputs": CASE["inputs"][:-2]},
])
def test_training_spec_rejects_invalid_lesson(fields):
    with pytest.raises(ValueError):
        probe_effects.validate({**CASE, **fields, "control": False})
