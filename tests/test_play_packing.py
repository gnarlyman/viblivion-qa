"""The logs of a finished session in a few small files (H-520)."""

import json
import os

import pytest

from vibqa.play import career, journal, packing, review, store
from vibqa.play.situation_v1 import watch
from vibqa.web import ai


def lines(rows):
    return b"".join(journal.dumps_line(r) for r in rows)


def answers(folder, name="mailbox", n=9):
    box = folder / name
    box.mkdir()
    for i in range(n):
        (box / f"act_{i:06d}.txt").write_text(f"turn {i}\nend\n", encoding="ascii")
        (box / f"obs_{i:06d}.json").write_text(json.dumps({"seq": i, "hp": 50.0, "max_hp": 60.0}))
    return box


@pytest.fixture
def folder(tmp_path):
    folder = tmp_path / "ai_sessions" / "played_001"
    folder.mkdir(parents=True)
    (folder / "turns.jsonl").write_bytes(lines(
        {"turn": i, "seq": i, "action": {"type": "wait"}, "after": {"cell_id": "0x1", "hp": 40 - i, "t": i}}
        for i in range(30)))
    (folder / "status.jsonl").write_bytes(lines(
        {"state": "playing" if i < 5 else "finished", "seq": 8, "location": f"Room {i}", "records": i}
        for i in range(6)))
    (folder / "result.json").write_text('{"stop_reason": "stopped"}')
    answers(folder)
    answers(folder, "mailbox_attempt1", 3)
    os.utime(folder / "turns.jsonl", ns=(1_700_000_000_123_456_700,) * 2)
    os.utime(folder / "status.jsonl", ns=(1_700_000_001_000_000_000,) * 2)
    return folder


def everything(folder):
    return {str(p.relative_to(folder)): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def seen(folder):
    with packing.mailbox(folder) as box:
        answers = sorted(p.name for p in box.iterdir())
    return (
        store.load_turns(folder), store.current_status(folder), career.last_state(folder),
        journal.signature(folder / "turns.jsonl"), list(review.rows(folder / "status.jsonl")),
        [d.name for d in store.session_dirs(folder.parent)], store._status_mtime(folder), answers,
    )


def test_every_reader_sees_the_same_and_unpacking_gives_back_every_byte(folder):
    was, before = everything(folder), seen(folder)
    out = packing.pack(folder, small=0)
    assert out["files"] == 2 + 18 + 6 and out["before"] > out["after"]
    assert sorted(p.name for p in folder.iterdir()) == [
        "mailbox", "mailbox.tar.xz", "mailbox_attempt1.tar.xz", "packed.json", "result.json", "status.json",
        "status.jsonl.xz", "turns.jsonl.xz", "turns.tail.jsonl"]
    assert seen(folder) == before
    assert packing.pack(folder, small=0)["files"] == 0
    assert packing.unpack(folder) == ["turns.jsonl", "status.jsonl", "mailbox", "mailbox_attempt1"]
    assert everything(folder) == was and seen(folder) == before


def test_the_page_has_what_it_shows_of_a_packed_session(folder):
    before = ai._mailbox_vitals(folder, store.current_status(folder))
    packing.pack(folder, small=0)
    # An older shim: no vitals.jsonl. The last answer stays where the page looks for it.
    assert [p.name for p in (folder / "mailbox").iterdir()] == ["obs_000008.json"]
    assert before and ai._mailbox_vitals(folder, store.current_status(folder)) == before
    last = json.loads(packing.end_of(folder / "turns.jsonl").read_bytes().splitlines()[-1])
    assert last["turn"] == 29 and packing.end_of(folder / "events.jsonl") == folder / "events.jsonl"


def test_a_session_with_vitals_leaves_no_mailbox(folder):
    (folder / "vitals.jsonl").write_bytes(b'{"hp": 1}\n')
    packing.pack(folder, small=0)
    assert not (folder / "mailbox").exists()


def test_the_tail_is_whole_lines_of_a_long_journal(folder, monkeypatch):
    assert packing.TAIL == watch.TAIL  # or the page of a packed session forecasts from fewer steps
    monkeypatch.setattr(packing, "TAIL", 300)
    packing.pack(folder, small=0)
    tail = (folder / "turns.tail.jsonl").read_bytes()
    rows = [json.loads(line) for line in tail.splitlines()]
    assert 0 < len(tail) <= 300 and rows[-1]["turn"] == 29 and rows[0]["turn"] > 20


def test_a_running_or_a_small_session_stays_as_it_is(folder):
    was = everything(folder)
    assert packing.pack(folder)["files"] == 0  # 4 MB and more
    (folder / "result.json").unlink()
    (folder / "status.jsonl").write_bytes(lines([{"state": "playing", "pid": os.getpid()}]))
    was = everything(folder)
    assert packing.pack(folder, small=0)["files"] == 0 and everything(folder) == was


def test_a_copy_that_differs_costs_no_original(folder, monkeypatch):
    was = everything(folder)
    real = packing._digest

    def broken(stream, into=None):
        size, sha = real(stream, into)
        return (size, sha) if into is not None else (size, "0" * 64)

    monkeypatch.setattr(packing, "_digest", broken)
    with pytest.raises(ValueError, match="not the same"):
        packing.pack(folder, small=0)
    now = everything(folder)
    assert all(now[name] == data for name, data in was.items())


def test_a_pass_that_was_cut_off_goes_on(folder, monkeypatch):
    was, before = everything(folder), seen(folder)
    took = []

    def some(path, info):
        took.append(path)
        if len(took) > 9:
            raise KeyboardInterrupt
        path.unlink()

    with monkeypatch.context() as patch:
        patch.setattr(packing, "_take", some)
        with pytest.raises(KeyboardInterrupt):
            packing.pack(folder, small=0)
    left = [p for p in (folder / "mailbox").iterdir()]
    assert 0 < len(left) < 18  # some of the mailbox is gone already, and its packed copy has all
    packing.pack(folder, small=0)
    assert seen(folder) == before
    packing.unpack(folder)
    assert everything(folder) == was


def test_an_original_that_goes_on_growing_stays(folder, monkeypatch):
    real = packing._aside

    def grows(path, info):
        real(path, info)
        with path.open("ab") as fh:
            fh.write(b'{"turn": 30}\n')

    monkeypatch.setattr(packing, "_aside", grows)
    with pytest.raises(ValueError, match="written to"):
        packing.pack(folder, small=0)
    assert (folder / "turns.jsonl").read_bytes().endswith(b'{"turn": 30}\n')


def test_a_mailbox_with_a_folder_in_it_is_left_alone(folder):
    (folder / "mailbox/inner").mkdir()
    was = everything(folder)
    with pytest.raises(ValueError, match="more in it"):
        packing.pack(folder, small=0)
    assert everything(folder) == was


def test_a_journal_that_is_not_there(folder):
    assert not journal.kept(folder / "none.jsonl")
    for ask in (journal.open_lines, journal.signature):
        with pytest.raises(FileNotFoundError):
            ask(folder / "none.jsonl")
    assert journal.read_lines(folder / "none.jsonl") == []


def test_two_at_a_time_do_not_pack_the_same_session(folder):
    with packing.alone(folder) as first, packing.alone(folder) as second:
        assert first and not second
    assert not (folder / packing.LOCK).exists()
    with packing.alone(folder) as again:
        assert again


def test_the_check_finds_a_packed_file_that_changed(folder):
    assert packing.check(folder) == []  # nothing is packed
    packing.pack(folder, small=0)
    assert packing.check(folder) == []
    path = folder / "turns.jsonl.xz"
    path.write_bytes(path.read_bytes()[:-20])
    (folder / "mailbox.tar.xz").write_bytes((folder / "mailbox_attempt1.tar.xz").read_bytes())
    wrong = packing.check(folder)
    assert len(wrong) == 2 and wrong[0].startswith("turns.jsonl") and wrong[1].startswith("mailbox ")


def test_the_check_finds_a_packed_file_that_nobody_wrote_down(folder):
    packing.pack(folder, small=0)
    path = folder / "packed.json"
    path.write_text(json.dumps({k: v for k, v in json.loads(path.read_text()).items() if k != "mailbox"}))
    assert packing.check(folder) == ["mailbox is packed, but not in packed.json"]
