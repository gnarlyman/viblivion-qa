import argparse
import json
import lzma

import pytest

from vibqa.play import outcome, review
from vibqa.play.soak import ChapterWriter, recording
from vibqa.rt_play import runner


def lines(*items):
    return b"".join(json.dumps(item).encode() + b"\n" for item in items)


def cli(folder, monkeypatch):
    parser = argparse.ArgumentParser()
    runner.add_rt_play_parser(parser.add_subparsers())
    args = parser.parse_args(["rt-play", "review", folder.name])
    monkeypatch.setattr(runner, "sessions_root", lambda cfg: folder.parent)
    return runner.rt_play_main(None, args)


@pytest.mark.parametrize("prefix", [True, False])
def test_shards_match_flat_and_packed_reports(tmp_path, monkeypatch, prefix):
    rows = [
        dict(turn=i, actor="model", action={"type": "wait"}, wall={"run_s": 5}, after={"cell_id": str(i)})
        for i in (1, 2, 3)
    ]
    (tmp_path / "result.json").write_text("{}")
    flat = tmp_path / "turns.jsonl"
    flat.write_bytes(lines(*rows))
    baseline = review.review(tmp_path)
    expected = outcome.summarize_session(tmp_path, place_of=str)
    assert expected["done"]["areas_visited"] == ["1", "2", "3"]
    flat.unlink()
    if prefix:
        (tmp_path / "turns.jsonl.xz").write_bytes(lzma.compress(lines(rows.pop(0))))
    for row in rows:
        with ChapterWriter(tmp_path) as writer:
            writer.append("turns", row)
            writer.append("status", {"records": row["turn"], "location": "city"})
            last = writer.current
    partial = last.parent / "000099"
    partial.mkdir()
    (partial / "turns.jsonl").write_bytes(lines(*rows))
    assert review.review(tmp_path) == baseline
    assert outcome.summarize_session(tmp_path, place_of=str) == expected
    assert cli(last, monkeypatch) == 0
    assert json.loads((last / "review.json").read_bytes())["turns"] == 1
    (last / "turns.jsonl.xz").write_bytes(b"")
    assert cli(tmp_path, monkeypatch) == 1
    assert not (tmp_path / "review.json").exists()
    with pytest.raises(ValueError, match="checksum"):
        outcome.summarize_session(tmp_path)


def test_flight_cli_and_terminal_observations(tmp_path, monkeypatch, capsys):
    (tmp_path / "result.json").write_text("{}")
    log = tmp_path / "flight_log"
    log.mkdir()

    def sample(frame):
        return dict(world_frame=frame, at=f"2026-12-29T01:00:0{frame}Z", cell_id=str(frame))

    def decision(n):
        return dict(
            sample(n), role="decision", turn=n, intent={"intent": "roam_heading"}, usage={"input_tokens": 5}
        )

    (log / "decisions.jsonl").write_bytes(
        lines({"role": "planner"}, decision(1), decision(3)) + b'{"partial"'
    )
    (log / "telemetry_10hz.jsonl.xz").write_bytes(lzma.compress(lines(*(sample(i) for i in range(6)))))
    assert cli(tmp_path, monkeypatch) == 0
    assert "unverified" in capsys.readouterr().out
    report = json.loads((tmp_path / "review.json").read_bytes())
    assert report["turns"] == 2 and report["seconds"] == 4
    assert report["minds"]["plans"] == 1 and report["minds"]["pick_tokens"] == 10
    assert report["by_action"]["roam_heading"]["times"] == 2
    assert outcome.summarize_session(tmp_path, place_of=str)["done"]["areas_visited"] == list("012345")
    (tmp_path / "turns.jsonl").write_bytes(lines({"turn": 1}).strip())
    assert list(recording.turns(tmp_path)) == [{"turn": 1}]
