"""Offline tests at the raw-to-packed chapter publication boundary."""

import hashlib
import threading
import time

import pytest

from vibqa.play import journal
from vibqa.play.soak import chapters as c


def test_rotation_under_50ms_with_a_blocked_packer_and_more_work_queued(tmp_path, monkeypatch):
    started, release = threading.Event(), threading.Event()
    copy = c.shutil.copyfileobj
    workers = []

    def hold(source, target, length):
        workers.append(threading.current_thread())
        started.set()
        assert release.wait(10)
        copy(source, target, length)

    monkeypatch.setattr(c.shutil, "copyfileobj", hold)
    clock = 0
    with c.ChapterWriter(tmp_path, capacity=1, clock=lambda: clock) as writer:
        rows = [dict(turn=i, text="a" * 64000) for i in range(32)]
        for row in rows:
            writer.append("turns", row)
        writer.append("status", {"turn": 31})
        first = writer.current
        raw = (first / "turns.jsonl").read_bytes()
        clock += 1800
        try:
            start = time.perf_counter()
            writer.append("turns", {"turn": 32})
            elapsed = time.perf_counter() - start
            assert elapsed < 0.050, f"rotation took {elapsed * 1000:.2f}ms"
            assert started.wait(5)
            assert workers[0].daemon and workers[0] is not threading.current_thread()
            assert (first / "turns.jsonl.xz.part").is_file()
            assert not (first / "turns.jsonl.xz").exists()
            receipt = c.metadata(first)["streams"]["turns"]
            assert "packed_bytes" not in receipt
            assert receipt["sha256"] == hashlib.sha256(raw).hexdigest()
            assert list(c.read_chapter(first)) == rows
            second = writer.current
            clock += 1800
            writer.append("turns", {"turn": 33})
            assert list(c.read_chapter(second)) == [{"turn": 32}]
            assert len(workers) == 1
            history = c.TurnHistory(writer, writer.turns, max_deferred=0)
            assert [r["turn"] for r in history] == list(range(34))
            assert [r["turn"] for r in reversed(history)] == list(range(33, -1, -1))
        finally:
            release.set()
    assert len(workers) == 4 and len(set(workers)) == 1 and not workers[0].is_alive()
    for folder in writer.root.iterdir():
        assert not list(folder.glob("*.part"))
        assert not (folder / "turns.jsonl").exists()
        size = (folder / "turns.jsonl.xz").stat().st_size
        assert c.metadata(folder)["streams"]["turns"]["packed_bytes"] == size
    assert list(c.read_chapter(first)) == rows
    assert journal.read_lines(tmp_path / "turns.tail.jsonl") == [{"turn": 33}]
    assert (tmp_path / "turns.tail.jsonl").stat().st_nlink == 1


def test_open_and_stale_readers_survive_atomic_seal_swap(tmp_path, monkeypatch):
    staged, swap = threading.Event(), threading.Event()
    write = journal.write_once

    def before_swap(path, info):
        write(path, info)
        if "packed_bytes" in info["streams"]["turns"]:
            staged.set()
            assert swap.wait(10)

    monkeypatch.setattr(journal, "write_once", before_swap)
    with c.ChapterWriter(tmp_path, capacity=1) as writer:
        writer.append("turns", {"turn": 0})
        writer.append("status", {"turn": 0})
        folder = writer.seal(wait=False)
        try:
            assert staged.wait(5)
            worker = writer._packer
            stale = c.metadata(folder)
            assert "packed_bytes" not in stale["streams"]["turns"]
            assert (folder / "seal.tmp").is_file()
            assert list(c.read_chapter(folder, "status")) == [{"turn": 0}]
            with c.verified_stream(folder, "turns", stale) as opened:
                swap.set()
                assert writer.seal(wait=True) is None  # barrier, no new chapter
                assert not worker.is_alive()
                assert "packed_bytes" in c.metadata(folder)["streams"]["turns"]
                assert opened.read() == b'{"turn":0}\n'
        finally:
            swap.set()
        for name in ("turns", "status"):
            assert not (folder / f"{name}.jsonl").exists()
            with c.verified_stream(folder, name, stale, reverse=True) as fp:
                assert fp.read() == b'{"turn":0}\n'
        stale["streams"]["turns"]["sha256"] = "0" * 64
        with pytest.raises(ValueError, match="checksum"), c.verified_stream(folder, "turns", stale):
            pytest.fail("accepted a different receipt")
        writer.append("turns", {"turn": 1})
        next_folder = writer.seal(wait=True)
        assert list(c.read_chapter(next_folder)) == [{"turn": 1}]
        assert (next_folder / "turns.jsonl.xz").exists()


def test_failed_packed_publication_preserves_raw_and_drains_later_chapters(tmp_path, monkeypatch):
    writer = c.ChapterWriter(tmp_path)
    writer.append("turns", {"turn": 1})
    writer.append("status", {"state": "ready"})
    first = writer.current
    write = journal.write_once

    def fail_once(path, info):
        write(path, info)
        if path.parent == first and "packed_bytes" in info["streams"]["turns"]:
            raise OSError("disk full")

    monkeypatch.setattr(journal, "write_once", fail_once)
    writer.seal(wait=False)
    writer.append("turns", {"turn": 2})
    second = writer.current
    with pytest.raises(OSError, match="disk full"):
        writer.close()
    assert writer._packer is None
    assert not list(first.glob("*.xz*")) and not (first / "seal.tmp").exists()
    assert list(c.read_chapter(first)) == [{"turn": 1}]
    assert list(c.read_chapter(first, "status")) == [{"state": "ready"}]
    assert list(c.read_chapter(second)) == [{"turn": 2}]
    assert (second / "turns.jsonl.xz").is_file()
