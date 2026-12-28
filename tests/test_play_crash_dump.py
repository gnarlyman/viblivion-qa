"""A crashed play game keeps its WER dump in the session folder (G-154)."""

from types import SimpleNamespace

from test_crash_dumps import minidump

from vibqa.ops import crash_dispatch
from vibqa.play import session


def _stopper(tmp_path, code, monkeypatch, dump):
    proc = SimpleNamespace(args=["C:/game/Oblivion64.exe", "-x"], pid=4242, poll=lambda: code)
    s = SimpleNamespace(proc=proc, mailbox=tmp_path / "mailbox", dir=tmp_path / "sess")
    s.dir.mkdir()
    s._keep_crash_dump = lambda p: session.PlaySession._keep_crash_dump(s, p)
    monkeypatch.setattr(session, "find_crash_dump", lambda exe, pid: dump if (exe, pid) == (
        "Oblivion64.exe", 4242) else None)
    return s


def test_crash_exit_moves_the_dump_into_the_session(tmp_path, monkeypatch):
    dump = tmp_path / "dumps" / "Oblivion64.exe.4242.dmp"
    dump.parent.mkdir()
    dump.write_bytes(b"MDMP")
    s = _stopper(tmp_path, 3221225477, monkeypatch, dump)
    info = session.PlaySession._stop_game(s, timeout_s=0.1)
    kept = s.dir / "crash" / "Oblivion64.exe.4242.dmp"
    assert info["crash_dump"] == str(kept) and kept.read_bytes() == b"MDMP" and not dump.exists()
    assert info["clean_exit"] is False and s.proc is None


def test_the_place_of_the_crash_is_recorded(tmp_path, monkeypatch):
    dump = tmp_path / "Oblivion64.exe.4242.dmp"
    dump.write_bytes(minidump(0x14006B1BC))
    info = session.PlaySession._stop_game(_stopper(tmp_path, 3221225477, monkeypatch, dump), timeout_s=0.1)
    assert info["crash_at"] == "Oblivion64.exe+0x6b1bc"


def test_second_teardown_dump_moves_too(tmp_path, monkeypatch):
    dumps = tmp_path / "dumps"
    dumps.mkdir()
    dump = dumps / "Oblivion64.exe.4242.dmp"
    dump.write_bytes(b"MDMP")
    second = dumps / "Oblivion64.exe(1).4242.dmp"
    second.write_bytes(b"MDMP2")
    (dumps / "Oblivion64.exe(1).999.dmp").write_bytes(b"other")
    s = _stopper(tmp_path, 3221225477, monkeypatch, dump)
    session.PlaySession._stop_game(s, timeout_s=0.1)
    assert (s.dir / "crash" / "Oblivion64.exe(1).4242.dmp").read_bytes() == b"MDMP2"
    assert not second.exists() and (dumps / "Oblivion64.exe(1).999.dmp").exists()


def test_normal_exit_looks_for_no_dump(tmp_path, monkeypatch):
    s = _stopper(tmp_path, 0, monkeypatch, None)
    info = session.PlaySession._stop_game(s, timeout_s=0.1)
    assert "crash_dump" not in info and info["clean_exit"] is True


def _hanging(tmp_path, monkeypatch, dump, grows):
    """A game that Windows holds while it writes the dump: it ends only when it is killed."""
    s = _stopper(tmp_path, None, monkeypatch, dump)
    s.launched, looks, killed = 0.0, [], []

    def poll():
        looks.append(1)
        if len(looks) in grows:
            dump.write_bytes(dump.read_bytes() + b"x")
        return 1 if killed else None

    s.proc.poll = poll
    monkeypatch.setattr(session, "crash_dump_path", lambda exe, pid: dump)
    monkeypatch.setattr(session, "kill_process_tree", lambda proc: killed.append(len(looks)))
    clock = iter(range(10**6))
    monkeypatch.setattr(session, "time", SimpleNamespace(
        monotonic=lambda: float(next(clock)), time=lambda: 0.0, sleep=lambda s: None))
    real = session.DumpWatch
    monkeypatch.setattr(session, "DumpWatch", lambda path: SimpleNamespace(
        path=path, writing=lambda w=real(path), n=iter(range(10**6)): w.writing(float(next(n)))))
    return s, killed


def test_a_game_that_writes_its_dump_is_not_killed_yet(tmp_path, monkeypatch):
    dump = tmp_path / "Oblivion64.exe.4242.dmp"
    dump.write_bytes(minidump(0x14006B1BC))
    s, killed = _hanging(tmp_path, monkeypatch, dump, grows=range(20, 60))
    info = session.PlaySession._stop_game(s, timeout_s=30.0)
    assert killed[0] > 60 and info["killed"] and info["clean_exit"] is False
    assert info["crash_at"] == "Oblivion64.exe+0x6b1bc" and info["exit_code"] == 0xC0000005


def test_the_wait_for_a_dump_ends(tmp_path, monkeypatch):
    dump = tmp_path / "Oblivion64.exe.4242.dmp"
    dump.write_bytes(minidump(0x14006B1BC))
    s, killed = _hanging(tmp_path, monkeypatch, dump, grows=range(10**6))
    assert session.PlaySession._stop_game(s, timeout_s=30.0)["killed"]
    assert killed and killed[0] <= session.DUMP_WAIT_S + 2


def test_a_crash_is_reported_and_a_clean_end_is_not(tmp_path, monkeypatch):
    told = []
    monkeypatch.setattr(crash_dispatch, "notify_and_enqueue_crash", lambda cfg, **what: told.append(what))
    s = SimpleNamespace(cfg=None, id="own_life_01", build={"id": 398}, dir=tmp_path)
    end = {"exit_code": 0x40000015, "crash_at": "OpenAL32.dll+0x27714b", "crash_dump": "F:/d.dmp"}
    session.PlaySession._report_crashes(s, "stopped", {"attempt0": {"exit_code": 0}, "final": end})
    assert [(t["who"], t["build_id"], t["phase"], t["crash_at"], t["dump_path"]) for t in told] == [
        ("own_life_01", 398, "on quit", "OpenAL32.dll+0x27714b", "F:/d.dmp")]
    for end in ({"exit_code": 0}, {"exit_code": session.CTRL_C}, {"exit_code": None}, {"error": "?"}):
        session.PlaySession._report_crashes(s, "game_exited", {"final": end})
    assert len(told) == 1


def test_a_report_that_fails_costs_nothing(tmp_path, monkeypatch, capsys):
    def broken(cfg, **what):
        raise OSError("locked")

    monkeypatch.setattr(crash_dispatch, "notify_and_enqueue_crash", broken)
    s = SimpleNamespace(cfg=None, id="own_life_01", build={}, dir=tmp_path)
    session.PlaySession._report_crashes(s, "game_exited", {"final": {"exit_code": 0xC0000005}})
    assert "locked" in capsys.readouterr().err
