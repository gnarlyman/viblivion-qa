"""AI play storage: the pictures of finished sessions as WebP, and the disk report."""

import json
import os
import stat
import zlib
from argparse import ArgumentParser
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from vibqa.play import retention as r
from vibqa.play.viewer import render_timeline
from vibqa.web.ai import register_ai_routes

CRASH = 0xC0000005


def write(path, doc):
    path.write_text(json.dumps(doc) + "\n", encoding="utf-8")


def view(shift=0, size=(160, 120)):
    """Smooth like a picture of the game, with the noise that makes a PNG of one large."""
    noise = Image.effect_noise(size, 12)
    ramp = Image.linear_gradient("L").resize(size).rotate(shift)
    return Image.merge("RGB", [Image.blend(ramp, noise, 0.2), noise.point(lambda v: v // 2), ramp])


@pytest.fixture
def folder(tmp_path):
    folder = tmp_path / "ai_sessions" / "retention_fixture"
    frames = folder / "frames"
    frames.mkdir(parents=True)
    for i in range(4):
        view(i * 40).save(frames / f"t{i:04d}.png")
    rows = [dict(actor="model" if i == 2 else "skill", turn=i, seq=i, frame=f"frames/t{i:04d}.png",
                 action={"type": "skill_step"}, before={"mode": 1}, after={"mode": 1}) for i in range(1, 4)]
    (folder / "turns.jsonl").write_bytes(b"".join(json.dumps(t).encode() + b"\n" for t in rows))
    write(folder / "manifest.json", dict(session_id=folder.name))
    status = dict(session_id=folder.name, state="finished", records=3, latest_frame="frames/t0003.png")
    write(folder / "status.jsonl", status)
    write(folder / "result.json", dict(session_id=folder.name, stop_reason="stopped"))
    render_timeline(folder, status, rows, refresh=False)
    return folder


def pictures(folder):
    return sorted(p.name for p in (folder / "frames").iterdir())


def test_every_picture_shrinks_and_every_reader_still_finds_it(folder, tmp_path):
    raw = (folder / "turns.jsonl").read_bytes()
    out = r.shrink(folder)
    assert out["converted"] == 4 and out["saved_bytes"] > 0 and out["skipped"] == 0
    assert pictures(folder) == [f"t{i:04d}.webp" for i in range(4)]
    assert (folder / "turns.jsonl").read_bytes() == raw  # the journals keep the names they have
    assert r.resolve_frame(folder, "frames/t0001.png") == "frames/t0001.webp"
    assert r.resolve_frame(folder, None) is None
    html = (folder / "timeline.html").read_text(encoding="utf8")
    assert "frames/t0003.webp" in html and ".png" not in html
    assert r.shrink(folder)["converted"] == 0
    app = FastAPI()
    register_ai_routes(app, tmp_path)
    client = TestClient(app)
    url = f"/api/ai/sessions/{folder.name}/frames/"
    for ext in ("png", "webp"):
        response = client.get(url + "t0001." + ext)
        assert response.headers["content-type"] == "image/webp"
        assert response.content == (folder / "frames/t0001.webp").read_bytes()
        assert client.get(url + "t0001." + ext + "?w=320").headers["content-type"] == "image/jpeg"
    (folder / "frames/t0001.webp").write_bytes(b"invalid")
    assert client.get(url + "t0001.png").status_code == 404
    assert client.get(url + "t0001.webp?w=160").status_code == 404


@pytest.mark.parametrize("sign", [
    dict(stop_reason="game_exited"), dict(stop_reason="obs_timeout"),
    dict(stop_reason="stopped", game={"final": {"exit_code": CRASH}}), "crash/x.dmp", "freeze.dmp"])
def test_a_crash_keeps_its_exact_pictures(folder, sign):
    if isinstance(sign, dict):
        write(folder / "result.json", dict(session_id=folder.name, **sign))
    else:
        (folder / sign).parent.mkdir(exist_ok=True)
        (folder / sign).write_bytes(b"MDMP")
    assert r.shrink(folder)["converted"] == 0
    assert pictures(folder) == [f"t{i:04d}.png" for i in range(4)]


@pytest.mark.parametrize("case", ["running", "not a picture", "another picture", "linked"])
def test_nothing_goes_without_a_good_copy(folder, tmp_path, case):
    source = folder / "frames/t0001.png"
    if case == "running":
        (folder / "result.json").unlink()
        write(folder / "status.jsonl", dict(state="playing", pid=os.getpid()))
    elif case == "not a picture":
        source.write_bytes(b"not PNG")
    elif case == "another picture":
        view(180).save(source.with_suffix(".webp"))
    else:
        os.link(source, tmp_path / "other.png")
    was = source.read_bytes()
    r.shrink(folder)
    assert source.read_bytes() == was


def test_a_pass_that_was_cut_off_goes_on(folder, monkeypatch):
    src = folder / "frames/t0001.png"
    unlink = type(src).unlink

    def held(path, *args, **kwargs):
        if path == src:
            raise PermissionError("a viewer has it open")
        return unlink(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(type(src), "unlink", held)
        assert r.shrink(folder)["skipped"] == 1
    assert src.is_file() and src.with_suffix(".webp").is_file()
    assert r.shrink(folder)["converted"] == 1
    assert "t0001.png" not in pictures(folder)
    assert "frames/t0001.webp" in (folder / "timeline.html").read_text(encoding="utf8")


def test_saves_are_off_limits(folder, tmp_path):
    nodes = tmp_path / "ai_sessions/_nodes"
    nodes.mkdir()
    moved = folder.rename(nodes / folder.name)
    assert r.shrink(moved)["converted"] == 0


def test_the_report_is_read_only_and_leaves_nodes_and_links_out(folder, tmp_path, capsys):
    nodes = folder.parent / "_nodes"
    nodes.mkdir()
    (nodes / "save.ess").write_bytes(b"x")
    before = {p: p.stat().st_mtime_ns for p in tmp_path.rglob("*")}
    data = r.report(folder.parent)
    assert data["session_count"] == 1 and data["sessions"][0]["state"] == "closed"
    assert data["png_bytes"] == sum(p.stat().st_size for p in (folder / "frames").iterdir())
    assert data["png_bytes"] < data["estimated_saving"] + data["png_bytes"] * 0.1 < data["bytes"]
    assert sum(data["retained_bytes_by_modified_day_utc"].values()) == data["bytes"]
    assert before == {p: p.stat().st_mtime_ns for p in tmp_path.rglob("*")}
    for sid in ["_nodes", "..", "../retention_fixture", "invalid/child"]:
        with pytest.raises(ValueError):
            r.report(folder.parent, session=sid)
    assert not r._plain(
        SimpleNamespace(st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT, st_mode=stat.S_IFDIR), True
    )
    args = parsed("storage", "--session", folder.name, "--json")
    assert r.storage_cli(folder.parent, args) == 0
    assert json.loads(capsys.readouterr().out)["sessions"][0]["session"] == folder.name
    assert pictures(folder) == [f"t{i:04d}.png" for i in range(4)]


def parsed(*words):
    from vibqa.play.cli import add_play_parser

    parser = ArgumentParser()
    add_play_parser(parser.add_subparsers())
    return parser.parse_args(["play", *words])


def test_the_command_packs_what_is_named_and_leaves_a_fresh_session_alone(folder, monkeypatch, capsys):
    monkeypatch.setattr(r.packing, "SMALL", 0)
    monkeypatch.setattr(r.packing.pack, "__kwdefaults__", {"small": 0})
    root = folder.parent
    assert r.pack_cli(root, parsed("pack", "--all", "--pictures")) == 0
    assert "1 left alone" in capsys.readouterr().out and (folder / "turns.jsonl").is_file()
    assert r.pack_cli(root, parsed("pack", folder.name, "--pictures")) == 0
    assert (folder / "turns.jsonl.xz").is_file() and pictures(folder)[0] == "t0000.webp"
    assert r.pack_cli(root, parsed("pack", folder.name, "--check")) == 0
    assert "1 packed sessions read back, 0 with" in capsys.readouterr().out
    (root / "other_01").mkdir()
    parts = [{p.name for p in root.iterdir() if zlib.crc32(p.name.encode()) % 3 == k} for k in range(3)]
    for k, part in enumerate(parts):  # each session in one part, whatever else is there
        r.pack_cli(root, parsed("pack", "--all", "--shard", f"{k}/3"))
        assert (f"of {len(part)}:" in capsys.readouterr().out) is bool(part)
    assert r.pack_cli(root, parsed("pack", folder.name, "--undo")) == 0
    assert (folder / "turns.jsonl").is_file() and not (folder / "packed.json").exists()
    for wrong in (["pack"], ["pack", "nobody"], ["pack", folder.name, "--all"]):
        with pytest.raises(SystemExit):
            r.pack_cli(root, parsed(*wrong))
