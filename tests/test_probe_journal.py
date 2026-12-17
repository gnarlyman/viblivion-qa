"""Journal replay requires the exact new saved entry for the selected quest."""

import hashlib

import pytest

from tests.test_probe_effects import BASE, _log
from vibqa import probe_effects, probes
from vibqa.compare.orchestrator import _probe_gate
from vibqa.compare.state_diff import StateSample
from vibqa.play import investigation, quest_log

QUEST = 0x42AB
OLD = (QUEST, 10, 0)
NEW = (QUEST, 20, 3)
CASE = {
    **BASE,
    "kind": "journal_update",
    "quest": f"{QUEST:08X}",
    "stage": 20,
    "entry": 3,
    "inputs": [*BASE["inputs"], "300 mouse_move -3 1", "302 mouse_button 0 down", "305 mouse_button 0 up"],
}


TOPIC = {
    **CASE, "topic": "The missing item", "speaker": "A" * 387 + "=", "settle_frames": 1500,
    "goodbye_move": [-185, 192], "label": "Speaker", "session_id": "test", "node_id": "node",
    "turn": 50, "model_turn": 5, "git_sha": "a" * 40,
    "inputs": [*BASE["inputs"], "280 mouse_move -10 20", "281 mouse_move -9 19",
               "284 mouse_button 0 down", "287 mouse_button 0 up"],
}


@pytest.mark.parametrize("shim", [True, False])
@pytest.mark.parametrize("variant", ["use", "omit", "goodbye"])
def test_topic_replay_needs_speaker_closure_inventory_and_exact_journal(tmp_path, monkeypatch, shim, variant):
    planned, entries = investigation._plan(TOPIC)
    assert len(entries) == len(planned) == 6
    spec = next(s for key, s in planned.items() if key.endswith(f"_{variant}_1"))
    control = variant != "use"
    active = variant != "omit"
    lines = probe_effects.timeline(spec)
    assert probes.mapped_trigger(spec, "\n".join(lines), lambda s: s) == 805
    if not active:
        with pytest.raises(ValueError, match="unexpectedly contains Activate"):
            probes.mapped_trigger(spec, "805 key_down 0x39\n", lambda s: s)
    assert any("0x39" in row for row in lines) == active
    assert any("mouse_move -10 20" in row for row in lines) == (not control)
    assert sum(int(row.split()[-1]) for row in lines if "mouse_move" in row) == {
        "use": 39, "omit": 0, "goodbye": 192
    }[variant]
    assert int(lines[-2].split()[0]) >= 805 + 1500 + 100
    seed = tmp_path / "seed.ess"
    seed.write_bytes(b"before")
    (tmp_path / "probe_after.ess").write_bytes(b"after")
    log = tmp_path / "input.log"
    log.write_text(_log(spec, shim))
    for frame in probes.schedule(spec)[0]:
        (tmp_path / f"{'vib' if shim else 'retail'}_f{frame:05d}.png").touch()
    states = [
        StateSample(n, n - 742, 2 if active and 825 <= n < (1150 if control else 2190) else 1,
                    BASE["source"], 1, (10, 20, 30), (0, 0))
        for n in range(780, 2650)
    ]
    before = (OLD,)
    expected = before if control else (NEW, OLD)
    after = expected
    monkeypatch.setattr(quest_log, "snapshot", lambda path, **kw: quest_log.SavedJournal(
        before if path == seed else after, QUEST,
    ))
    monkeypatch.setattr(probe_effects, "dialogue_visible", lambda path, speaker: active)
    monkeypatch.setattr(probe_effects, "inventory_counts", lambda path: {1: 2})

    def evaluate():
        return probes.evaluate(spec, states, shim=shim, input_log=log, trigger_frame=63,
                               seed=seed, output=tmp_path)

    result = evaluate()
    assert result["passed"] and probe_effects.journal_measured(result), result
    assert result["activate_delivered"] is active
    assert not probe_effects.journal_measured(dict(result, inventory_unchanged=False))
    after = (*expected, (QUEST + 1, 10, 0))
    assert not evaluate()["passed"]
    after = expected
    monkeypatch.setattr(probe_effects, "dialogue_visible", lambda path, speaker: not active)
    assert not evaluate()["passed"]
    monkeypatch.setattr(probe_effects, "dialogue_visible", lambda path, speaker: active)
    monkeypatch.setattr(probe_effects, "inventory_counts", lambda path: {1: 2 if path == seed else 3})
    assert not evaluate()["passed"]


@pytest.mark.parametrize("changes", [
    {"settle_frames": 285}, {"settle_frames": 10000}, {"goodbye_move": [0, 700]},
    {"goodbye_move": [-19, 39]}, {"goodbye_move": [None, 30]}, {"topic": ""}, {"speaker": "unknown"},
])
def test_unsafe_topic_not_replayed(changes):
    with pytest.raises(ValueError):
        probes.script(probes.make_spec({**TOPIC, **changes}, control=False))


@pytest.mark.parametrize("control", [False, True])
@pytest.mark.parametrize("shim", [False, True])
def test_journal_replay_and_compare_gate(tmp_path, monkeypatch, control, shim):
    spec = probes.make_spec(CASE, control=control)
    inventory = probes.make_spec({**CASE, "kind": "inventory", "changes": {"0000004F": 1}}, control=control)
    shots, _ = probes.schedule(spec)
    assert spec["action_frame"] + 280 in shots
    timeline = probe_effects.timeline(inventory)
    assert probe_effects.timeline(spec) == timeline
    assert probes.script(spec).endswith("\n".join(timeline) + "\n")
    seed = tmp_path / "seed.ess"
    seed.write_bytes(b"before")
    saves = tmp_path / "Saves"
    saves.mkdir()
    assert probe_effects.archive_snapshot(spec, saves, tmp_path) is None
    (saves / "quicksave.ess").write_bytes(b"after")
    after = probe_effects.archive_snapshot(spec, saves, tmp_path)
    assert after == tmp_path / "probe_after.ess"
    log = tmp_path / "input.log"
    log.write_text(_log(spec, shim))
    states = [
        StateSample(n, n - 742, 2 if not control and 987 <= n < 1113 else 1,
                    BASE["source"], 1, (10, 20, 30), (0, 0))
        for n in range(780, 1340)
    ]
    before_entries = (OLD,)
    after_entries = (OLD,) if control else (NEW, OLD)

    def snapshot(path, *, expected_sha256):
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected_sha256
        entries = before_entries if path == seed else after_entries
        return None if entries is None else quest_log.SavedJournal(entries, QUEST)

    monkeypatch.setattr(quest_log, "snapshot", snapshot)

    def evaluate():
        return probes.evaluate(
            spec, states, shim=shim, input_log=log, trigger_frame=63, seed=seed, output=tmp_path,
        )

    evidence = evaluate()
    assert evidence["passed"], evidence
    assert evidence["menu_seen"] is not control
    assert evidence["returned_to_game"] is True
    before_click = next(s for s in states if s.frame == 1106)
    before_click.mode = 2 if control else 1
    assert not evaluate()["passed"]
    before_click.mode = 1 if control else 2
    assert evidence["journal_before"] == [[CASE["quest"], 10, 0]]
    assert _probe_gate(evidence, evidence, expected_kind="journal_update")[0]["passed"]
    for fields in (
        {"journal_before": None}, {"journal_after": None}, {"activate_delivered": control},
        {"menu_seen": control}, {"returned_to_game": False}, {"snapshot_sha256": BASE["save_sha256"]},
    ):
        assert not _probe_gate(evidence, {**evidence, **fields}, expected_kind="journal_update")[0]["passed"]

    for entries in (None, (NEW, OLD) if control else (OLD,), (NEW,), (OLD, (QUEST, 20, 4)),
                    (NEW, NEW, OLD), (NEW, OLD, (QUEST, 30, 4)), ()):
        after_entries = entries
        assert not evaluate()["passed"]
    after_entries = (OLD,) if control else (NEW, OLD)
    for entries in (None, (OLD, OLD), (NEW, OLD)):
        before_entries = entries
        assert not evaluate()["passed"]
    before_entries = (OLD,)
    after_entries += ((0x8765, 1, 3),)
    assert evaluate()["passed"]
    save_frame = evidence["first_post_frame"] + 405 + (742 if shim else 0)
    save_sample = next(s for s in states if s.frame == save_frame)
    save_sample.mode = 2
    assert not evaluate()["passed"]
    after.unlink()
    assert not evaluate()["passed"]


@pytest.mark.parametrize("changes", [
    {"quest": "000042ab"}, {"quest": "00000000"}, {"stage": -1}, {"stage": True}, {"entry": "3"},
    {"inputs": [*CASE["inputs"], "73 mouse_button 0 down", "76 mouse_button 0 up"]},
])
def test_journal_spec_requires_typed_identity_and_one_click(changes):
    with pytest.raises(ValueError):
        probes.script(probes.make_spec({**CASE, **changes}, control=False))
