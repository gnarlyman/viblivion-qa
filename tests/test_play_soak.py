import ctypes
import json
from queue import Queue
from types import SimpleNamespace

import pytest

from vibqa.play import ipc, retention
from vibqa.play.soak import ChapterWriter, QuarantineLedger, TurnRing, read_chapter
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


@pytest.mark.parametrize("stream", ["turns", "status", "driver_io"])
def test_corrupt_tail_detected_before_first_row(tmp_path, stream):
    with ChapterWriter(tmp_path) as writer:
        writer.append(stream, {"turn": 3})
        folder = writer.current
    with (folder / f"{stream}.jsonl").open("ab") as f:
        f.write(b'{"turn":4}\n')
    with pytest.raises(ValueError, match="checksum"):
        next(read_chapter(folder, stream))


def test_interrupted_writer_never_publishes_or_reuses_partial_data(tmp_path, monkeypatch):
    from vibqa.play import journal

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
