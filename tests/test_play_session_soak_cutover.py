"""The live PlaySession, with no engine or model required."""

import json
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from vibqa.play import career, journal, packing, retention, running, store
from vibqa.play.ipc import video
from vibqa.play.session import PlayOptions, PlaySession, SessionEnd
from vibqa.play.soak.chapters import TurnRing, metadata
from vibqa.play.soak.explain import explain


def player(tmp_path, mode="rt-play"):
    cfg = SimpleNamespace(artifacts_root=tmp_path, sandboxes_dir=tmp_path,
                          shim_dll=tmp_path / "fake.dll", shim_dll_is_custom=False)
    play = PlaySession(
        cfg, exe_path=tmp_path / "game.exe", build={"id": 406},
        driver=SimpleNamespace(name=mode, model="offline"),
        options=PlayOptions(decision_mode=mode, real_time=mode == "rt-play", senses=3, keep_sandbox=True),
        session_id="soak",
    )
    play.symbols = SimpleNamespace(shim_rvas=lambda: {})
    return play


def test_session_rolls_while_live_and_finalizes_all_records(tmp_path, monkeypatch):
    play = player(tmp_path)
    assert isinstance(play.turns, TurnRing)
    monkeypatch.setattr(play, "seed_save", lambda: Path(__file__))

    def simulate():
        # Same timing as a real deferred model decision, straddling a rotation.
        play.state = "playing"
        now = 0
        play._chapters.clock = lambda: now
        play._chapters.seal()
        for i in range(260):
            row = dict(turn=i, actor="model" if i % 2 else "harness", action={"type": "wait"},
                       before={"cell_id": str(i + 1)}, after={"cell_id": str(i + 2)})
            play._remember_turn(row)
            if i == 129:
                delayed = row
                now += 1801
                continue
            play._append_turn(row)
            if i == 130:
                play._append_turn(delayed)
            play._status(force=True)
            play._append("driver_io.jsonl", {"turn": i})
        assert store.current_status(play.dir)["turn"] == 130
        assert len(store.load_turns(play.dir)) == 260
        assert len(play.turns) == 128
        assert play._history()[0]["turn"] == 0
        assert [r["turn"] for r in play._history()] == list(range(260))
        assert [r["turn"] for r in reversed(play._history())] == list(reversed(range(260)))
        raise SessionEnd("max_turns", "simulation")

    monkeypatch.setattr(play, "preflight", simulate)
    result = play.run()
    assert result["stop_reason"] == "max_turns", result["detail"]
    assert (result["records"], result["model_turns"], result["harness_turns"]) == (260, 130, 130)
    assert store.current_status(play.dir)["state"] == "finished"
    assert store.current_status(play.dir)["records"] == 260
    assert json.loads((play.dir / "result.json").read_bytes())["records"] == 260
    assert json.loads((play.dir / "review.json").read_bytes())["turns"] == 260
    assert "Turn 1" in explain(play.dir, 1)
    assert [r["turn"] for r in store.load_turns(play.dir)] == list(range(260))
    assert len(list(retention.iter_records(play.dir, "driver_io"))) == 259
    assert list(retention.iter_records(play.dir, "status"))[-1]["turn"] == 130
    assert not list(play.dir.glob("turns.jsonl*"))
    path = play.dir / "turns.jsonl"
    with journal.open_lines(path) as stream:
        data = stream.read()
    assert len(data.splitlines()) == 260
    assert journal.signature(path)[0] == len(data)
    assert career.last_state(play.dir)["cell_id"] == "261"
    assert json.loads(packing.end_of(path).read_bytes().splitlines()[-1])["turn"] == 259
    seals = [metadata(p) for p in sorted((play.dir / "chapters").iterdir())]
    assert [s["counters"]["records"] for s in seals] == [0, 129, 260]
    assert play._chapters._packer is None
    for seal in seals:
        for name in ("turns", "status"):
            receipt = seal["streams"][name]
            if receipt["rows"]:
                packed = play.dir / "chapters" / seal["chapter"] / f"{name}.jsonl.xz"
                assert packed.stat().st_size == receipt["packed_bytes"]
                assert not packed.with_suffix("").exists()


def test_meter_preserves_transitions_evicted_before_first_sample(tmp_path):
    play = player(tmp_path)
    play.running = {"pid": 42, "born": 9, "cell_loads": 13, "loads": 3}
    for i in range(500):
        play._remember_turn({"turn": i, "before": {"cell_id": i + 1}, "after": {"cell_id": i + 2}})
    meter = running.CellLoads()
    for _ in range(2):
        sample = dict(pid=42, born=9)
        meter.sample(play, sample)
        assert sample["cell_loads"] == 513
    assert play.running["loads"] == 3


@pytest.mark.parametrize("mode,enabled", [("classic", False), ("situation-v1", False), ("rt-play", True)])
def test_launch_and_adopt_capture_mode(tmp_path, monkeypatch, mode, enabled):
    play = player(tmp_path, mode)
    monkeypatch.delenv("VIBQA_LIVE_VIDEO", raising=False)
    monkeypatch.delenv("VIBQA_TURN_NO_BMP", raising=False)
    assert (play._env().get("VIBQA_TURN_NO_BMP") == "1") == enabled
    assert isinstance(play.turns, TurnRing) == enabled
    running.adopt(tmp_path, play.mailbox, None, log=tmp_path / "log", no_bmp=enabled)
    assert f"no_bmp {int(enabled)}" in (tmp_path / "adopt.txt").read_text().splitlines()
    monkeypatch.setenv("VIBQA_LIVE_VIDEO", "0")
    assert "VIBQA_TURN_NO_BMP" not in play._env()


def test_unavailable_tap_rebinds_same_game_to_bmp(tmp_path, monkeypatch):
    play = player(tmp_path)
    play._video = video.TurnVideo(2)
    play._video.tap = SimpleNamespace(close=lambda: None)
    play.mailbox.mkdir(parents=True)
    play.sandbox.mkdir()
    play.seq = 15
    play.proc = object()
    monkeypatch.setattr(running, "park", lambda box, place, proc: proc is play.proc)
    monkeypatch.setattr(play, "_wait_obs", lambda seq, timeout: {"seq": seq})
    assert play._restore_bmp() == {"seq": 0}
    assert play._video.tap is None
    assert "no_bmp 0" in (play.sandbox / "adopt.txt").read_text().splitlines()
    play.frames.mkdir()
    Image.new("RGB", (20, 10), "blue").save(play.mailbox / "frame_000000.bmp")
    assert play._frame_png(0) == "frames/t0000.png"
    play._settle_frames(False)
    assert (play.frames / "t0000.webp").is_file()


@pytest.mark.parametrize("crashed", [True, False])
def test_shm_webp_and_crash_ring_without_mailbox(tmp_path, crashed):
    play = player(tmp_path)
    play.frames.mkdir(parents=True)
    play._video = video.TurnVideo(2)
    frame = BytesIO()
    Image.new("RGB", (20, 10), "red").save(frame, "JPEG")
    play._video.tap = SimpleNamespace(
        poll_jpeg=lambda **kw: SimpleNamespace(jpeg_bytes=frame.getvalue()), close=lambda: None)
    assert play._frame_png(0) == "frames/t0000.png"
    for i in range(1, 6):
        assert play._frame_later(i) == f"frames/t{i:04d}.png"
    assert [n for n, _ in play._video.recent] == ["t0004", "t0005"]
    play._settle_frames(crashed)
    assert not play.mailbox.exists()
    assert play.manifest["shm_frames"] == 6
    for i in range(6):
        extension = "png" if crashed and i >= 4 else "webp"
        with Image.open(play.frames / f"t{i:04d}.{extension}") as im:
            assert im.format == extension.upper()
            im.load()
    assert len(list(play.frames.iterdir())) == 6


def test_gate_error_while_shim_still_has_the_file_open(tmp_path, monkeypatch):
    play = player(tmp_path)
    play.mailbox.mkdir(parents=True)
    notice = play.mailbox / "gate_error.json"
    notice.write_text("offset_missing")
    read = Path.read_text
    seen = []

    def locked(path, **kwargs):
        seen.append(path)
        if len(seen) == 1:
            raise PermissionError
        return read(path, **kwargs)

    monkeypatch.setattr(Path, "read_text", locked)
    with pytest.raises(SessionEnd, match="gate_error: offset_missing"):
        play._check_shim_end()
    assert seen == [notice, notice]


@pytest.mark.parametrize("fresh", [False, True])
def test_seed_save_takeover_without_career_node(tmp_path, monkeypatch, fresh):
    play = player(tmp_path)
    play.fresh = fresh
    play.dir.mkdir(parents=True)
    play._video = video.TurnVideo(2)
    play.cfg.shim_dll.touch()
    monkeypatch.setattr(play, "seed_save", lambda: Path(__file__))
    monkeypatch.setattr(play, "_ini_overrides", list)
    monkeypatch.setattr(running, "differs", lambda *a, **kw: None)
    monkeypatch.setattr(running, "alive", lambda game: True)
    monkeypatch.setattr(running, "quit_parked", lambda game: True)
    monkeypatch.setattr(running, "Attached", lambda pid, exe: SimpleNamespace(pid=pid))
    connected = []
    monkeypatch.setattr(play._video, "attach", connected.append)

    def adopt(game, save, *args, **kw):
        assert save == Path(__file__)
        assert kw["no_bmp"]
        return {"steps": 4}

    monkeypatch.setattr(running, "take_over", adopt)
    game = dict(pid=17, exe="Oblivion64.exe", place=str(tmp_path), since="2026-01-01T00:00:00Z",
                sessions=["prior"], loads=3, cell_loads=19)
    assert play._take_over(game) is (not fresh)
    if fresh:
        assert not connected
    else:
        assert connected == [17]
        assert play.running["loads"] == 4
        assert play.running["cell_loads"] == 19
        assert play.running["sessions"] == ["prior", play.id]


def test_reused_shm_does_not_publish_preload_frame(tmp_path):
    play = player(tmp_path)
    play.frames.mkdir(parents=True)
    play.manifest["take_over"] = {"ok": True}
    play.cur = {"capture": {"shm": 1}}
    play._video = video.TurnVideo(2)
    fresh = BytesIO()
    Image.new("RGB", (20, 10), "green").save(fresh, "JPEG")
    shots = iter([SimpleNamespace(jpeg_bytes=b"old cell"), SimpleNamespace(jpeg_bytes=fresh.getvalue())])
    play._video.tap = SimpleNamespace(poll_jpeg=lambda **kw: next(shots), close=lambda: None)
    play._opening_frame()
    assert play.frame0 is None and not play._video.recent
    assert play._frame_later(1) == "frames/t0000.png"
    play._settle_frames(False)
    assert play.manifest["shm_frames"] == 1
    with Image.open(play.frames / "t0000.webp") as im:
        assert im.getpixel((0, 0))[1] > 110


def test_shm_fallback_waits_for_sustained_miss_or_shim_failure(tmp_path):
    play = player(tmp_path)
    play._video = video.TurnVideo(2)
    state = {"failed": False, "age": 1.0}
    play._video.tap = SimpleNamespace(
        failed=lambda: state["failed"],
        miss_age_s=lambda: state["age"],
        close=lambda: None,
    )
    play._video.misses = 3
    assert play._shm_fallback_due() is False
    state["age"] = 5.1
    assert play._shm_fallback_due() is True
    state["age"] = 0.2
    state["failed"] = True
    assert play._shm_fallback_due() is True
    play._video.misses = 2
    assert play._shm_fallback_due() is False
    play._video.misses = 0
    assert play._shm_fallback_due() is False
    assert play._shm_miss_since is None


def test_shm_fallback_tracks_own_timer_without_tap_age(tmp_path, monkeypatch):
    from vibqa.play import session as sess_mod

    play = player(tmp_path)
    play._video = video.TurnVideo(2)
    play._video.tap = SimpleNamespace(close=lambda: None)
    now = {"t": 100.0}
    monkeypatch.setattr(sess_mod.time, "monotonic", lambda: now["t"])
    play._video.misses = 1
    assert play._shm_fallback_due() is False
    play._video.misses = 3
    now["t"] = 104.0
    assert play._shm_fallback_due() is False
    now["t"] = 105.1
    assert play._shm_fallback_due() is True
    play._video.misses = 0
    assert play._shm_fallback_due() is False
    assert play._shm_miss_since is None
