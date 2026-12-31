import ctypes
import hashlib
import json
import lzma
from queue import Queue
from types import SimpleNamespace

import pytest

from vibqa.play import ipc, journal, retention
from vibqa.play.soak import ChapterWriter, QuarantineLedger, TurnRing, chapters, read_chapter
from vibqa.rt_play import shm_bridge as rt


def test_rotate_all_streams_together_and_restart(tmp_path):
    now = 100
    with ChapterWriter(tmp_path, clock=lambda: now, capacity=2) as writer:
        writer.append("turns", {"turn": 10, "actor": "human"})
        now += 1799
        writer.append("status", {"state": "playing"})
        writer.append("driver_io", {"call": 1})
        first = writer.current
        assert not (first / "seal.json").exists()
        now += 1
        writer.append("status", {"state": "stopping"})
        writer.append("turns", {"turn": 11, "actor": "skill"})
        second = writer.current
        assert first != second
        assert list(read_chapter(first, "status")) == [{"state": "playing"}]
        assert list(retention.iter_records(tmp_path, "driver_io")) == [{"call": 1}]
        assert [r["turn"] for r in retention.iter_records(tmp_path)] == [10]
        assert writer.counters.status() == {"turn": 1, "records": 2}
    writer.close()
    with pytest.raises(ValueError, match="closed"):
        writer.append("status", {})
    seal = json.loads((second / "seal.json").read_bytes())
    assert seal["counters"]["skill_turns"] == 1
    assert seal["streams"]["driver_io"]["bytes"] == 0
    with ChapterWriter(tmp_path) as resumed:
        resumed.append("turns", {"turn": 12, "actor": "model"})
        assert resumed.current.name == "000003"
        assert resumed.counters.status() == {"turn": 2, "records": 3}
    assert [r["turn"] for r in retention.iter_records(tmp_path)] == [10, 11, 12]


@pytest.mark.parametrize("torn", [b"", b'{"turn": 13, "act'])
def test_the_record_of_a_session_that_was_ended_is_sealed_later(tmp_path, torn):
    # Nobody could go on from the saves of batch1_knight_173, and its running game was lost over it.
    now = 100
    writer = ChapterWriter(tmp_path, clock=lambda: now)
    writer.append("turns", {"turn": 10, "actor": "model"})
    now += 1800
    writer.append("turns", {"turn": 11, "actor": "skill"})
    writer.append("turns", {"turn": 12, "actor": "model"})
    writer._drain()
    folder = writer.current
    writer._close_files()  # its process is gone
    with (folder / "turns.jsonl").open("ab") as fp:
        fp.write(torn)
    assert chapters.mend(tmp_path) == folder and chapters.mend(tmp_path) is None
    assert [r["turn"] for r in retention.iter_records(tmp_path)] == [10, 11, 12]
    seal = chapters.metadata(folder)
    assert (seal["first_turn"], seal["last_turn"]) == (11, 12)
    assert seal["counters"]["records"] == 3 and seal["counters"]["model_turns"] == 2
    assert chapters.mend(tmp_path / "none") is None


def test_packed_receipts_and_detached_bounded_tail(tmp_path):
    tail = tmp_path / "turns.tail.jsonl"
    with ChapterWriter(tmp_path, capacity=180) as writer:
        for turn in range(160):
            writer.append("turns", {"turn": turn})
        writer.append("status", {"state": "done"})
        writer.append("driver_io", {"call": 1})
        folder = writer.current
        original = {p.stem: p.read_bytes() for p in folder.glob("*.jsonl")}
        raw_id = (folder / "turns.jsonl").stat().st_ino
    streams = chapters.metadata(folder)["streams"]
    for name in ("turns", "status"):
        assert not (folder / f"{name}.jsonl").exists()
        file = folder / f"{name}.jsonl.xz"
        assert lzma.decompress(file.read_bytes()) == original[name]
        assert streams[name]["packed_bytes"] == file.stat().st_size
        assert streams[name]["bytes"] == len(original[name])
        assert streams[name]["sha256"] == hashlib.sha256(original[name]).hexdigest()
    assert (folder / "driver_io.jsonl").read_bytes() == original["driver_io"]
    assert tail.stat().st_nlink == 1 and tail.stat().st_ino != raw_id
    assert tail.read_bytes().splitlines() == original["turns"].splitlines()[-128:]


@pytest.mark.parametrize("damage", [b'{"turn":4}\n', b""])
def test_packing_checks_uncompressed_hash_and_size_before_replacing_raw_seal(tmp_path, monkeypatch, damage):
    writer = ChapterWriter(tmp_path)
    writer.append("turns", {"turn": 3})
    folder = writer.current
    monkeypatch.setattr(chapters.shutil, "copyfileobj", lambda src, dest, length: dest.write(damage))
    with pytest.raises(ValueError, match="checksum"):
        writer.close()
    assert (folder / "turns.jsonl").read_bytes() == b'{"turn":3}\n'
    assert list(read_chapter(folder)) == [{"turn": 3}]
    assert "packed_bytes" not in chapters.metadata(folder)["streams"]["turns"]
    assert not list(folder.glob("*.xz*"))


def test_history_mixes_legacy_seal_packed_and_live_shards(tmp_path, monkeypatch):
    rows = [{"turn": i, "text": "x" * 70000} for i in range(6)]
    with ChapterWriter(tmp_path, capacity=1) as writer:
        with monkeypatch.context() as patch:
            patch.setattr(chapters, "_pack", lambda *args: None)
            writer.append("turns", rows[0])
            legacy = writer.seal(wait=True)
        assert "packed_bytes" not in chapters.metadata(legacy)["streams"]["turns"]
        for i in (1, 3, 2):
            writer.append("turns", rows[i])
        packed = writer.seal(wait=True)
        assert (packed / "status.jsonl").stat().st_size == 0
        writer.append("turns", rows[4])
        writer.append("turns", rows[5])
        history = chapters.TurnHistory(writer, writer.turns, max_deferred=1)
        assert list(history) == rows
        assert list(reversed(history)) == rows[::-1]
    assert list(reversed(history)) == rows[::-1]
    path = tmp_path / "turns.jsonl"
    with journal.open_lines(path) as stream:
        assert journal.signature(path)[0] == len(stream.read())
    assert journal.read_lines(tmp_path / "turns.tail.jsonl") == rows[-1:]


@pytest.mark.parametrize("stream", ["turns", "status", "driver_io"])
def test_corrupt_tail_detected_before_first_row(tmp_path, stream):
    with ChapterWriter(tmp_path) as writer:
        writer.append(stream, {"turn": 3})
        folder = writer.current
    with next(folder.glob(f"{stream}.jsonl*")).open("ab") as f:
        f.write(b'{"turn":4}\n')
    with pytest.raises(ValueError, match="checksum"):
        next(read_chapter(folder, stream))


def test_interrupted_writer_never_publishes_or_reuses_partial_data(tmp_path, monkeypatch):
    with monkeypatch.context() as patch:

        def fail(*args):
            raise OSError("full")

        patch.setattr(journal, "write_once", fail)
        with pytest.raises(OSError, match="full"), ChapterWriter(tmp_path) as writer:
            writer.append("turns", {"turn": 5})
            folder = writer.current
    with pytest.raises(ValueError, match="not sealed"):
        list(retention.iter_records(folder))
    with ChapterWriter(tmp_path) as writer:
        writer.append("turns", {"turn": 6})
        assert writer.current != folder
    assert list(retention.iter_records(tmp_path)) == [{"turn": 6}]


def test_corrupt_index_cannot_hide_turn(tmp_path):
    with ChapterWriter(tmp_path) as writer:
        writer.append("turns", {"turn": 8})
        seal = writer.current / "seal.json"
    info = json.loads(seal.read_bytes())
    info["first_turn"] = 9
    seal.write_text(json.dumps(info))
    with pytest.raises(ValueError, match="seal checksum"):
        next(retention.iter_records(tmp_path, at=8))


def test_history_bound_and_lifetime_counters():
    history = TurnRing(4)
    for i in range(20000):
        history.append({"actor": ("skill", "model", "human", "harness")[i % 4], "turn": i})
    assert len(history) == 4
    assert history[-1]["turn"] == 19999
    assert history.counters.status() == {"turn": 10000, "records": 20000}
    assert history.counters.skill_turns == history.counters.harness_turns == 5000
    assert list(reversed(history)) == history[::-1]


def test_backoff_scope_decay_and_nonblocking_incidents():
    events = Queue(maxsize=1)
    now = 0
    q = QuarantineLedger(clock=lambda: now, base_s=2, max_s=4, decay_s=10, anomalies=events)
    key = ("open", "door", "stage1")
    assert q.fail(*key, "locked") == 2
    now = 1
    assert q.fail(*key, "locked") == 1
    assert q.remaining("open", "door", "stage2") == 0
    assert q.remaining("open", "gate", "stage1") == 0
    assert q.remaining("check", "door", "stage1") == 0
    now = 2
    assert q.fail(*key, "locked") == 4
    assert q.dropped == 1
    incident = events.get_nowait()
    report = incident.submit(SimpleNamespace(record_raw_incident=lambda **kw: kw), session_id="example")
    assert report["kind"] == "AIPlayAnomaly"
    assert report["meta"]["target_id"] == "door"
    now = 30
    assert q.fail(*key, "locked") == 2
    q.success(*key)
    assert q.remaining(*key) == 0


def test_shm_snapshot_input_and_frame_eviction():
    stream = rt.RtStreamBridge.from_buffer()
    raw = b'{"hp":42,"possessions":{"items":[]}}'
    ctypes.memmove(ctypes.addressof(stream.hdr) + rt.RT_OBS_OFFSET, raw, len(raw))
    stream.hdr.obs_len = len(raw)
    stream.hdr.obs_gen = 2
    stream.hdr.world_frame = 50
    closed = []
    frames = iter(rt.CapturedVideoFrame(n, n, 50 + n, 2, 2, b"jpeg") for n in (1, 1, 2, 3))
    tap = SimpleNamespace(poll_jpeg=lambda **kw: next(frames), close=lambda: closed.append(True))
    with ipc.TurnStreamBridge(stream, tap, capacity=2) as bridge:
        snap = bridge.read_snapshot()
        assert snap.fast.world_frame == 50
        snap.observation["possessions"]["items"].append(1)
        assert bridge.read_snapshot().observation["possessions"]["items"] == []
        bridge.read_snapshot()
        bridge.read_snapshot()
        assert [frame.seq for frame in bridge.frames] == [2, 3]
        assert bridge.environment()["VIBQA_RT_STREAM"] == "1"
        assert bridge.send_inputs(
            ipc.Inputs(held_diks=frozenset({17}), mouse_dx=3, taps=(57,), clicks=(0,))
        ) == (1, 2)
        assert stream.hdr.held_dik_lo == 1 << 17
        assert stream.hdr.accum_mouse_dx == 3
        assert stream.hdr.taps[1].arg0 == 57
        with pytest.raises(ValueError):
            bridge.send_inputs(ipc.Inputs(taps=(57,) * 33))
        assert stream.hdr.tap_write_seq == 2
    assert not stream.hdr.held_dik_lo and not bridge.frames
    bridge.close()
    assert closed == [True]
    with pytest.raises(RuntimeError, match="closed"):
        bridge.read_snapshot()
