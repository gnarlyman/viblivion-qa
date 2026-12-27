"""AI play storage. Only synthetic opt-in sessions may be modified by these tests."""

import json
import os
import random
import stat
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from vibqa.play import retention as r
from vibqa.play.viewer import render_timeline
from vibqa.web.ai import register_ai_routes


def write(path, doc):
    path.write_text(json.dumps(doc) + "\n", encoding="utf-8")


def fixture(root):
    docs = root / "docs"
    docs.mkdir()
    folder = root / "ai_sessions" / "retention_fixture"
    frames = folder / "frames"
    frames.mkdir(parents=True)
    image = Image.frombytes("RGB", (160, 120), random.Random(2).randbytes(160 * 120 * 3))
    for i in range(9):
        image.save(frames / f"t{i:04d}.png")
    rows = [
        dict(
            actor="skill",
            phase="travel",
            seq=i - 1,
            turn=i,
            action={"type": "skill_step"},
            before={"mode": 1},
            after={"mode": 1},
            frame=f"frames/t{i:04d}.png",
        )
        for i in range(1, 9)
    ]
    rows[2]["after"]["mode"] = 2
    rows[3]["phase"] = "dialogue"
    rows[4]["actor"] = "human"
    rows[5]["phase"] = "checkpoint"
    rows.append(dict(actor="model", turn=9, seq=None, frame=rows[1]["frame"]))
    (folder / "turns.jsonl").write_bytes(b"".join(json.dumps(t).encode() + b"\n" for t in rows))
    write(folder / "driver_io.jsonl", dict(screenshot="frames/t0007.png"))
    write(folder / "manifest.json", dict(session_id=folder.name, compact_skill_frames=True))
    status = dict(
        session_id=folder.name,
        state="finished",
        goal="new_game",
        driver="mock",
        records=len(rows),
        latest_frame="frames/t0008.png",
        turn=9,
    )
    write(folder / "status.jsonl", status)
    write(
        folder / "result.json",
        dict(
            session_id=folder.name,
            finished_at="2026-01-01T00:00:00Z",
            records=len(rows),
            stop_reason="complete",
        ),
    )
    render_timeline(folder, status, rows, refresh=False)
    return folder, docs


@pytest.mark.parametrize("end, shrinks", [("stopped", True), ("game_exited", False)])
def test_a_stretch_that_was_stopped_is_made_smaller_and_a_crash_stays_as_it_is(tmp_path, end, shrinks):
    # Each stretch of a career ends with "stopped", and none of them was ever eligible (H-520).
    folder, docs = fixture(tmp_path)
    write(folder / "result.json", {**json.loads((folder / "result.json").read_text()), "stop_reason": end})
    assert bool(r.compact_closed(folder, docs=docs)["converted"]) is shrinks


def test_only_unique_in_game_steps_and_evidence_links(tmp_path):
    folder, docs = fixture(tmp_path)
    frames = folder / "frames"
    originals = {p.name: p.read_bytes() for p in frames.iterdir()}
    raw = (folder / "turns.jsonl").read_bytes()
    out = r.compact_closed(folder, docs=docs)
    assert out["converted"] == 1 and out["saved_bytes"] > 0
    assert r.resolve_frame(folder, "frames/t0001.png") == "frames/t0001.webp"
    assert r.resolve_frame(folder, "frames/t0002.png") == "frames/t0002.png"
    assert r.resolve_frame(folder, None) is None
    assert not (frames / "t0001.png").exists()
    assert (folder / "turns.jsonl").read_bytes() == raw
    for name, data in originals.items():
        if name != "t0001.png":
            assert (frames / name).read_bytes() == data
    html = (folder / "timeline.html").read_text(encoding="utf8")
    assert html.count("frames/t0001.webp") == 2 and "frames/t0001.png" not in html
    assert r.compact_closed(folder, docs=docs)["converted"] == 0
    app = FastAPI()
    register_ai_routes(app, tmp_path)
    client = TestClient(app)
    url = f"/api/ai/sessions/{folder.name}/frames/"
    for ext in ("png", "webp"):
        response = client.get(url + "t0001." + ext)
        assert response.headers["content-type"] == "image/webp"
        assert response.content == (frames / "t0001.webp").read_bytes()
        assert client.get(url + "t0001." + ext + "?w=320").headers["content-type"] == "image/jpeg"
    assert client.get(url + "t0002.png").content == originals["t0002.png"]
    (frames / "t0001.webp").write_bytes(b"invalid")
    assert client.get(url + "t0001.png").status_code == 404
    assert client.get(url + "t0001.webp?w=160").status_code == 404


@pytest.mark.parametrize(
    "case", ["legacy", "wrong_id", "live", "cited", "interrupted", "bad_frame", "existing", "bad_log"]
)
def test_fail_closed(tmp_path, case):
    d, docs = fixture(tmp_path)
    source = d / "frames/t0001.png"
    if case == "legacy":
        write(d / "manifest.json", dict(session_id=d.name))
    if case == "wrong_id":
        write(d / "manifest.json", dict(session_id="another", compact_skill_frames=True))
    if case == "live":
        write(d / "status.jsonl", dict(session_id=d.name, records=9, state="playing"))
    if case == "cited":
        (docs / "report.md").write_text(f"[repro]({d.name}-audit.json)")
    if case == "interrupted":
        (d / "result.json").unlink()
    if case == "bad_frame":
        source.write_bytes(b"not PNG")
    if case == "existing":
        source.with_suffix(".webp").write_bytes(b"wrong")
    if case == "bad_log":
        with (d / "turns.jsonl").open("ab") as f:
            f.write(b"{")
    original = source.read_bytes()
    if case == "bad_log":
        with pytest.raises(ValueError):
            r.compact_closed(d, docs=docs)
    else:
        assert not r.compact_closed(d, docs=docs)["converted"]
    assert source.read_bytes() == original


def test_resume_after_published_copy_before_timeline(tmp_path, monkeypatch):
    d, docs = fixture(tmp_path)
    src = d / "frames/t0001.png"

    def interruption(*args):
        raise OSError("full disk")

    with monkeypatch.context() as patch:
        patch.setattr(r, "_relink", interruption)
        with pytest.raises(OSError):
            r.compact_closed(d, docs=docs)
    assert src.is_file() and src.with_suffix(".webp").is_file()
    assert r.compact_closed(d, docs=docs)["converted"] == 1
    assert not src.exists()


def test_report_is_read_only_excludes_nodes_and_links(tmp_path, capsys):
    d, docs = fixture(tmp_path)
    nodes = d.parent / "_nodes"
    nodes.mkdir()
    (nodes / "save.ess").write_bytes(b"x")
    before = {p: p.stat().st_mtime_ns for p in tmp_path.rglob("*")}
    data = r.report(d.parent, docs=docs, scan_turns=True)
    assert data["session_count"] == 1
    assert data["eligible_bytes"] == (d / "frames/t0001.png").stat().st_size
    assert data["estimated_saving"] > 0
    assert sum(data["retained_bytes_by_modified_day_utc"].values()) == data["bytes"]
    assert before == {p: p.stat().st_mtime_ns for p in tmp_path.rglob("*")}
    for sid in ["_nodes", "..", "../retention_fixture", "invalid/child"]:
        with pytest.raises(ValueError):
            r.report(d.parent, docs=docs, session=sid)
    assert not r._plain(
        SimpleNamespace(st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT, st_mode=stat.S_IFDIR), True
    )
    args = SimpleNamespace(session=d.name, json=True, scan_turns=False, limit=1)
    assert r.storage_cli(d.parent, args) == 0
    assert json.loads(capsys.readouterr().out)["session_count"] == 1


def test_linked_sources_never_changed(tmp_path):
    d, docs = fixture(tmp_path)
    src = d / "frames/t0001.png"
    os.link(src, tmp_path / "other.png")
    assert r.compact_closed(d, docs=docs)["converted"] == 0
    assert src.is_file()


def test_compaction_rechecks_copy_before_unlink(tmp_path, monkeypatch):
    d, docs = fixture(tmp_path)
    src = d / "frames/t0001.png"

    def corrupt(folder, names):
        dest = src.with_suffix(".webp")
        dest.write_bytes(bytes(dest.stat().st_size))

    monkeypatch.setattr(r, "_relink", corrupt)
    assert r.compact_closed(d, docs=docs)["converted"] == 0
    assert src.is_file()


def test_nested_node_path_is_off_limits(tmp_path):
    sub = tmp_path / "_nodes"
    sub.mkdir()
    folder, docs = fixture(sub)
    assert r.compact_closed(folder, docs=docs)["converted"] == 0
    assert (folder / "frames/t0001.png").is_file()


def test_viewer_holding_png_leaves_both_copies_until_retry(tmp_path, monkeypatch):
    folder, docs = fixture(tmp_path)
    src = folder / "frames/t0001.png"
    unlink = type(src).unlink

    def held(path, *args, **kwargs):
        if path == src:
            raise PermissionError("sharing violation")
        return unlink(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(type(src), "unlink", held)
        assert r.compact_closed(folder, docs=docs)["skipped"] == 1
    assert src.is_file() and src.with_suffix(".webp").is_file()
    assert r.compact_closed(folder, docs=docs)["converted"] == 1
    assert not src.exists()


def test_storage_cli_never_compacts_even_opted_in_session(tmp_path, capsys):
    from argparse import ArgumentParser

    from vibqa.play.cli import add_play_parser

    folder, _ = fixture(tmp_path)
    parser = ArgumentParser()
    add_play_parser(parser.add_subparsers())
    args = parser.parse_args(["play", "storage", "--session", folder.name, "--json"])
    assert r.storage_cli(folder.parent, args) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["sessions"][0]["session"] == folder.name
    assert (folder / "frames/t0001.png").is_file()
    assert not list((folder / "frames").glob("*.webp"))
