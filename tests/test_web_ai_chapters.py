"""Chapter-backed sessions share the lifetime and live observation readers."""

import json
import lzma

import pytest

from vibqa.play.soak import ChapterWriter
from vibqa.web import ai, ai_lifetime, ai_reports, ai_soak


def status(ms, checkpoint="base_t00003"):
    return dict(checkpoint_id=checkpoint, t_ms=ms, turn=2, tokens={"input": ms * 2})


def turn(n):
    obs = dict(cell_id="0001", world_frame=n, possessions={"items": []})
    return dict(turn=n, after=obs)


def test_cut_uses_first_announcement_across_rotation_and_live_appends(tmp_path):
    d = tmp_path / "base"
    with ChapterWriter(d) as writer:
        writer.append("status", status(17))
        first = writer.seal()
        writer.append("status", status(88))
        (d / "status.json").write_text(json.dumps(status(107)))
        assert ai_lifetime._cut(tmp_path, "base", "base_t00003")["time_ms"] == 17
        assert ai_lifetime._cut(tmp_path, "base", "base_t00008") == {}
        writer.append("status", status(91, "base_t00008"))
        assert ai_lifetime._cut(tmp_path, "base", "base_t00008")["input"] == 182
        assert ai._current_status(d)["t_ms"] == 107
    assert ai_lifetime._cut(tmp_path, "base", "base_t00008")["time_ms"] == 91
    (first / "status.jsonl.xz").write_bytes(lzma.compress(b'{"t_ms":999}\n'))
    assert ai_lifetime._cut(tmp_path, "base", "base_t00003")["time_ms"] == 88


def test_snapshot_can_only_prove_the_time_at_the_save_record(tmp_path):
    d = tmp_path / "base"
    d.mkdir()
    snapshot = d / "status.json"
    snapshot.write_text(json.dumps(dict(status(91), records=4)))
    assert ai_lifetime._cut(tmp_path, "base", "base_t00003")["time_ms"] == 91
    snapshot.write_text(json.dumps(dict(status(912), records=40)))
    assert not ai_lifetime._cut(tmp_path, "base", "base_t00003")


def test_ignore_abandoned_chapter_and_partial_tail(tmp_path):
    d = tmp_path / "base"
    abandoned = d / "chapters/000001"
    abandoned.mkdir(parents=True)
    (abandoned / "status.jsonl").write_text(json.dumps(status(5)) + "\n")
    with ChapterWriter(d) as writer:
        writer.append("status", status(80))
        assert ai_lifetime._cut(tmp_path, "base", "base_t00003")["time_ms"] == 80
        assert ai._current_status(d)["t_ms"] == 80
    tail = d / "chapters/000003"
    tail.mkdir()
    (tail / "status.jsonl").write_bytes(b'{"checkpoint_id":"base_t00008","t_ms":120')
    assert ai_lifetime._cut(tmp_path, "base", "base_t00008") == {}


@pytest.mark.parametrize("mode", ["legacy", "xz", "open", "sealed"])
def test_live_and_archived_readers_and_index_signatures(tmp_path, mode, monkeypatch):
    monkeypatch.setattr(ai, "_apparel_catalog", lambda: None)
    monkeypatch.setattr(ai.watch, "look", lambda steps, *_: {"observed": steps[-1]["world_frame"]})
    d = tmp_path / "base"
    d.mkdir()
    (d / "manifest.json").write_text("{}")
    before = ai_reports._signature(tmp_path, "base", False)
    with ChapterWriter(d) as writer:
        if mode in ("legacy", "xz"):
            for stream, row in (("turns", turn(12)), ("status", status(101))):
                data = (json.dumps(row) + "\n").encode()
                file = d / (stream + ".jsonl")
                if mode == "xz":
                    file = file.with_suffix(".jsonl.xz")
                    data = lzma.compress(data)
                file.write_bytes(data)
        else:
            writer.append("turns", turn(12))
            writer.append("status", status(101))
            if mode == "sealed":
                writer.seal()
            # Archives and volumes without hardlinks may lack the fast tail.
            (d / "turns.tail.jsonl").unlink(missing_ok=True)
        assert ai._current_status(d)["t_ms"] == 101
        assert ai._live_equipment(d, {}, None)["turn"] == 12
        path = ai._turn_path(d)
        assert ai._watched(path, ai._sig(path), ai._Same({}, (0, 0)), None, tmp_path)["observed"] == 12
        assert ai_reports._signature(tmp_path, "base", False) != before
        assert ai_lifetime._cut(tmp_path, "base", "base_t00003")["time_ms"] == 101


def test_same_code_park_counts_as_handover_in_both_reports(tmp_path, monkeypatch):
    from vibqa.play.soak.process_run import EngineProcessRun

    monkeypatch.setattr(ai_soak, "probe_process", lambda pid: ("dead", None))
    run = EngineProcessRun(17, 100, 406)
    for i, sid in enumerate(("first", "second")):
        d = tmp_path / sid
        with ChapterWriter(d) as writer:
            writer.append("turns", turn(1))
        game = dict(pid=17, born=100, since=100, build=406, parked=i == 0, loads=i, cell_loads=i + 1)
        (d / "manifest.json").write_text(json.dumps(dict(code="same", build={"id": 406})))
        (d / "result.json").write_text(json.dumps(dict(running=game, handover=False)))
        (d / "proc_metrics.jsonl").write_text(json.dumps(dict(game, at=102 + i)) + "\n")
        run.ingest_session(d)
    health = run.summary()
    report = ai_soak.report(tmp_path, now=110)["runs"][0]
    assert report["handovers"] == health.handovers == 1
    assert report["releases"] == health.releases == 0
    assert report["chapters"] == health.chapters == 2
    assert report["cell_loads"] == health.cell_loads == 2
    assert report["loads"] == health.save_loads == 1


def test_seed_is_an_origin_and_not_a_missing_checkpoint(tmp_path):
    d = tmp_path / "base"
    d.mkdir()
    (d / "manifest.json").write_text(json.dumps({"seed_save_sha256": "a" * 64}))
    (d / "status.json").write_text(json.dumps(status(100, "seed:weye.ess")))
    issues = ai_lifetime.lifetime(d)["issues"]
    assert "History begins at an imported save." in issues
    assert "The latest checkpoint is unavailable." not in issues


def test_chapter_fork_stops_at_first_save_and_excludes_later_time(tmp_path):
    parent = tmp_path / "base"
    digest = "a" * 64
    nid = "base_t00003"
    node = tmp_path / "_nodes" / nid
    node.mkdir(parents=True)
    (node / "node.json").write_text(json.dumps(dict(
        session_id="base", turn=3, node_id=nid, parent="new_game:base", save_sha256=digest,
    )))
    with ChapterWriter(parent) as writer:
        writer.append("status", status(30))
        writer.seal()
        writer.append("status", status(90))
    (parent / "manifest.json").write_text("{}")
    (parent / "result.json").write_text(json.dumps(dict(virtual_ms=90, stop_reason="dead")))
    branch = tmp_path / "branch"
    with ChapterWriter(branch) as writer:
        writer.append("status", status(7, nid))
        (branch / "manifest.json").write_text(json.dumps(dict(from_node=nid, seed_save_sha256=digest)))
        result = ai_lifetime.lifetime(branch)
        assert result["total"]["time_ms"] == 37
        assert result["survival"]["deaths"] == []
