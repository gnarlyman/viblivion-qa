from pathlib import Path

from vibqa.crash_dumps import (
    DumpWatch,
    crash_dump_path,
    dump_written_since,
    find_crash_dump,
    is_crash_exit_code,
)


def test_crash_exit_codes() -> None:
    assert is_crash_exit_code(0xC0000374)
    assert is_crash_exit_code(-1073740940)  # 0xC0000374 as a signed returncode
    assert not is_crash_exit_code(0)
    assert not is_crash_exit_code(1)
    assert not is_crash_exit_code(None)


def test_find_crash_dump_by_pid(tmp_path: Path) -> None:
    (tmp_path / "Oblivion64.exe.1234.dmp").write_bytes(b"MDMP" + b"0" * 64)
    (tmp_path / "Oblivion64.exe.999.dmp").write_bytes(b"MDMP")
    assert find_crash_dump("Oblivion64.exe", 1234, folder=tmp_path, wait_s=1.0) == (
        tmp_path / "Oblivion64.exe.1234.dmp"
    )
    assert find_crash_dump("Oblivion64.exe", 4321, folder=tmp_path, wait_s=0.0) is None


def test_find_crash_dump_with_wer_numbered_name(tmp_path: Path) -> None:
    # WER sometimes writes `<exe>(1).<pid>.dmp`; 18 dumps were orphaned that way.
    numbered = tmp_path / "Oblivion64.exe(1).2468.dmp"
    numbered.write_bytes(b"MDMP" + b"0" * 64)
    assert crash_dump_path("Oblivion64.exe", 2468, folder=tmp_path) == numbered
    assert find_crash_dump("Oblivion64.exe", 2468, folder=tmp_path, wait_s=1.0) == numbered
    assert crash_dump_path("Oblivion64.exe", 13579, folder=tmp_path) == (
        tmp_path / "Oblivion64.exe.13579.dmp"
    )


def test_dump_watch_follows_numbered_name(tmp_path: Path) -> None:
    watch = DumpWatch(crash_dump_path("Oblivion64.exe", 55, folder=tmp_path), settle_s=5.0)
    assert not watch.writing(now=0.0)
    (tmp_path / "Oblivion64.exe(1).55.dmp").write_bytes(b"MDMP" + b"0" * 10)
    assert watch.writing(now=1.0)
    assert watch.path == tmp_path / "Oblivion64.exe(1).55.dmp"


def test_dump_watch_holds_only_while_growing(tmp_path: Path) -> None:
    path = tmp_path / "Oblivion64.exe.77.dmp"
    watch = DumpWatch(path, settle_s=5.0)
    assert not watch.writing(now=0.0)  # no file yet
    path.write_bytes(b"MDMP" + b"0" * 10)
    assert watch.writing(now=1.0)  # appeared
    assert watch.writing(now=5.5)  # unchanged for 4.5 s: still inside settle_s
    assert not watch.writing(now=6.5)  # settled: no longer holds the timeout
    path.write_bytes(b"MDMP" + b"0" * 20)
    assert watch.writing(now=7.0)  # grew again


def test_dump_watch_ignores_stale_dump_from_reused_pid(tmp_path: Path) -> None:
    path = tmp_path / "Oblivion64.exe.88.dmp"
    path.write_bytes(b"MDMP" + b"0" * 10)
    watch = DumpWatch(path)
    assert not watch.writing(now=0.0)
    assert crash_dump_path("Oblivion64.exe", 88, folder=tmp_path) == path


def test_dump_written_since(tmp_path: Path) -> None:
    path = tmp_path / "Oblivion64.exe.99.dmp"
    assert not dump_written_since(path, 0.0)
    path.write_bytes(b"MDMP")
    mtime = path.stat().st_mtime
    assert dump_written_since(path, mtime)
    assert not dump_written_since(path, mtime + 60.0)  # older than the run: stale PID reuse
