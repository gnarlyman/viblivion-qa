"""A crashed play game keeps its WER dump in the session folder (G-154)."""

from types import SimpleNamespace

from test_crash_dumps import minidump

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
