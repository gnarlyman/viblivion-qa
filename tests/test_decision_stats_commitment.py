"""Contract between the pilot and the two existing Decisions payloads."""

import json
import time

from vibqa.play.decision_stats import DecisionStatsCollector


def test_transition_only_flush_and_snapshot_isolation(tmp_path):
    clock = [1.0]
    ds = DecisionStatsCollector(clock=lambda: clock[0])
    path = tmp_path / "decision_stats.json"
    assert "commitment" not in ds.card_summary()
    assert "commitment" not in ds.snapshot()["live"]
    ds.on_commitment_change(
        event="acquire",
        turn=1,
        quest="Aid",
        expedition_id="gate",
        site="Tower",
        milestone="Bridge",
        unused_extra=object(),
    )
    assert ds.flush_json(path)
    ds.on_commitment_change(event="pause", turn=2, blocker="Danger", untried_ways=["Top", "West"])
    assert not ds.flush_json(path)
    clock[0] += 1
    assert ds.flush_json(path)
    assert not ds.flush_json(path)
    saved = json.loads(path.read_bytes())["live"]["commitment"]
    assert saved["quest"] == "Aid" and saved["site"] == "Tower" and saved["event"] == "pause"
    assert "Danger" in ds.card_summary()["commitment"]
    assert saved["untried_ways"] == ["Top", "West"] and "unused_extra" not in saved
    snap = ds.snapshot()["live"]["commitment"]
    snap["history"][0]["event"] = "modified"
    snap["untried_ways"].clear()
    assert ds.snapshot()["live"]["commitment"] == saved
    ds.on_commitment_change(event="resume", turn=3)
    assert "Danger" not in ds.card_summary()["commitment"]
    ds.on_commitment_change(event="surrender", turn=4, reason="No other exits")
    assert "commitment" not in ds.card_summary()
    assert ds.snapshot()["live"]["commitment"]["reason"] == "No other exits"
    ds.on_commitment_change(event="acquire", turn=5, site="New site")
    assert ds.snapshot()["live"]["commitment"]["quest"] is None
    ds.on_commitment_change(event="close", turn=6)
    assert "commitment" not in ds.card_summary()


def test_bounded_even_for_escaped_input():
    ds = DecisionStatsCollector()
    for i, word in enumerate(["\\", '"', "\x00", "😁", "長", "a", "t\t", "🤺"]):
        text = word * 10000
        ds.on_commitment_change(
            event="advance",
            turn=i,
            quest=text,
            expedition_id="x",
            site=text,
            phase=text,
            milestone=text,
            blocker=text,
            reason=text,
            untried_ways=[text] * 500,
            way_left=text,
            way_back_later=text,
        )
        detail = ds.snapshot()["live"]["commitment"]
        assert len(detail["untried_ways"]) <= 3
        assert len(json.dumps(detail).encode()) <= 4096
        assert len(json.dumps({"commitment": ds.card_summary()["commitment"]}).encode()) <= 160
    assert len(detail["history"]) == 4
    ds.on_commitment_change(event="unexpected", turn=10)
    assert ds.snapshot()["live"]["commitment"] == detail


def test_commitment_change_latency():
    ds = DecisionStatsCollector()
    timings = []
    for i in range(2000):
        t = time.perf_counter_ns()
        ds.on_commitment_change(
            event="reject_leave",
            turn=i,
            quest="Allies for Bruma",
            site="Tsunami",
            milestone="Reach bridge",
            phase="riding",
            untried_ways=("Bridge", "Gate"),
            reason="The lift moved while planning",
            way_left="Two doors",
        )
        timings.append(time.perf_counter_ns() - t)
    assert sorted(timings)[1899] < 100_000
