"""AI-578: where a session lost its time, read from its own files."""

import json

from vibqa.play import review, trip
from vibqa.play.nav import walker


def _step(turn, kind, x, seconds=1.0, *, ref=None, target=None):
    return {"turn": turn, "actor": "skill", "action": {"type": "skill_step", "kind": kind},
            "after": {"pos": [x, 0.0, 0.0], "target": {"ref": target} if target else None},
            "result": {"stop_reason": "completed"}, "wall": {"run_s": seconds},
            **({"because": {"why": "goes to it", "ref": ref}} if ref else {})}


def _move(turn, action, outcome, x=0.0, **more):
    return {"turn": turn, "actor": "model", "action": action, "after": {"pos": [x, 0.0, 0.0]},
            "model_obs": {"nearby": [{"ref": "00000F00", "name": "Metal Gate"}]},
            "result": {"stop_reason": outcome, "go_to": {"outcome": outcome, **more}}}


def _write(path, name, rows):
    (path / name).parent.mkdir(exist_ok=True)
    (path / name).write_text("".join(json.dumps(r) + "\n" for r in rows) + '{"cut off', encoding="utf-8")


def _found(tmp_path, turns):
    _write(tmp_path, "turns.jsonl", turns)
    return {f["kind"]: f for f in reversed(review.review(tmp_path)["findings"])}


GATE = {"type": "go_to", "ref": "00000F00"}


def test_looks_that_never_found_their_target_are_named(tmp_path):
    looks = [_step(i, "sweep" if i > 2 else "aim", 10.0, 0.5, ref="00000F00") for i in range(8)]
    _write(tmp_path, "status.jsonl", [{"records": 0, "location": "Xedilian"}])
    found = _found(tmp_path, [*looks, _move(8, GATE, "arrived_no_target")])["looked in vain"]
    assert found["seconds"] == 4.0 and found["turns"] == (0, 7) and found["where"].startswith("Xedilian")
    assert found["text"] == "8 looks for Metal Gate 00000F00 from 1 spot, during go_to Metal Gate 00000F00"
    looks[-1]["after"]["target"] = {"ref": "0x00000F00"}  # the last one found it
    assert "looked in vain" not in _found(tmp_path, [*looks, _move(8, GATE, "arrived")])


def test_a_walk_that_comes_back_to_the_same_spot_is_named(tmp_path):
    out = [_step(i, "walk", x) for i, x in enumerate((0, 200, 400, 600, 400, 200, 0))]
    found = _found(tmp_path, [*out, _move(7, GATE, "stuck")])["doubled back"]
    assert found["turns"] == (0, 6) and found["seconds"] == 6.0
    straight = [_step(i, "walk", 200.0 * i) for i in range(7)]
    assert "doubled back" not in _found(tmp_path, [*straight, _move(7, GATE, "arrived")])


def test_the_same_failure_at_the_same_place_is_named(tmp_path):
    rows = [r for n in range(4) for r in (
        _step(2 * n, "walk", 5.0, 3.0), _move(2 * n + 1, GATE, "shut_gate"))]
    found = _found(tmp_path, rows)["same again"]
    assert found["seconds"] == 9.0 and "4 times at the same place with shut_gate" in found["text"]
    for n, row in enumerate(r for r in rows if r["actor"] == "model"):  # always somewhere else: on her way
        row["after"]["pos"] = [1000.0 * n, 0.0, 0.0]
    assert "same again" not in _found(tmp_path, rows)


def test_waiting_and_long_acts_are_named_and_the_minds_are_counted(tmp_path):
    waits = [{**_step(i, "", 0.0, 2.0), "actor": "harness", "action": {"type": "wait"}} for i in range(4)]
    cast = [_step(i + 4, "practice_cast", 0.0, 40.0) for i in range(2)]
    listen = [_step(7, "listen", 0.0, 30.0)]
    _write(tmp_path, "situation/choices.jsonl", [
        {"source": "decision", "tokens": 900, "cost_usd": 0.0001}, {"source": "obvious", "tokens": 0}])
    _write(tmp_path, "situation/plans.jsonl", [
        {"turn": 3, "why": "a step failed: go to 00000F00 (stuck)", "cost_usd": 0.03}])
    found = _found(tmp_path, [*waits, *cast, _move(6, {"type": "practice"}, "gained", gains=1), *listen,
                              _move(8, {"type": "wait"}, "time_limit")])
    assert found["no move"]["seconds"] == 8.0 and found["stood still"]["seconds"] == 30.0
    assert found["took long"]["text"] == "practice (gained) practice_cast 80 s, gains: 1"
    assert "go to 00000F00 (stuck)" in found["plan step failed"]["text"]
    out = review.write(tmp_path)
    assert (out["minds"]["asked"], out["minds"]["pick_tokens"], out["minds"]["plans"]) == (1, 900, 1)
    assert json.loads((tmp_path / "review.json").read_text(encoding="utf-8"))["turns"] == 9
    assert "practice 80 s" in review.text(out) and "... and" in review.text(out, 1)


def test_every_step_of_a_walk_says_what_it_is_for():
    class Session:
        why = None

    s = Session()
    trip.because(s, "goes to it", "00000F00")
    assert s.why == {"why": "goes to it", "ref": "00000F00"}
    trip.because(s, walker.going_round("round"))
    assert s.why == {"why": "something bars the way: takes another one"}
    trip.because(s, None)
    assert s.why is None
