import ctypes
import struct
import sys
from pathlib import Path

import pytest

from vibqa.crash_dumps import (
    SAME_KEPT,
    DumpWatch,
    crash_dump_path,
    crash_place,
    dump_written_since,
    find_crash_dump,
    is_crash_exit_code,
    keep_dump,
    report_crashes,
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


@pytest.fixture
def two_drives(tmp_path: Path, monkeypatch) -> tuple[Path, Path]:
    """The dumps on one drive and the session on another: a rename between them fails (WinError 17)."""
    dumps, home = tmp_path / "F" / "dumps", tmp_path / "E" / "life_01_008" / "crash"
    dumps.mkdir(parents=True)
    rename = Path.replace

    def replace(self: Path, target) -> Path:
        if tmp_path / "E" in Path(target).parents:
            raise OSError(17, "The system cannot move the file to a different disk drive")
        return rename(self, target)

    monkeypatch.setattr(Path, "replace", replace)
    return dumps, home


def test_a_dump_on_another_drive_is_kept_there_and_the_session_says_where(two_drives) -> None:
    dumps, home = two_drives
    first, second = dumps / "Oblivion64.exe.29792.dmp", dumps / "Oblivion64.exe(1).29792.dmp"
    first.write_bytes(b"MDMP")
    second.write_bytes(b"MDMP2")
    (dumps / "Oblivion64.exe.1.dmp").write_bytes(b"other")
    kept = keep_dump(first, "Oblivion64.exe", 29792, home, "life_01_008")
    assert kept == dumps / "kept" / "life_01_008" / first.name and kept.read_bytes() == b"MDMP"
    assert [p.name for p in dumps.glob("*.dmp")] == ["Oblivion64.exe.1.dmp"]  # out of what WER rotates
    assert (home / "where.txt").read_text(encoding="utf-8").split("\n")[:2] == [
        str(kept), str(kept.parent / second.name)]


def test_a_dump_nobody_can_move_is_still_named(two_drives, monkeypatch) -> None:
    dumps, home = two_drives
    dump = dumps / "Oblivion64.exe.5.dmp"
    dump.write_bytes(b"MDMP")

    def locked(self, target):
        raise PermissionError("in use")

    monkeypatch.setattr(Path, "replace", locked)
    assert keep_dump(dump, "Oblivion64.exe", 5, home, "s") == dump and dump.exists()
    assert (home / "where.txt").read_text(encoding="utf-8").strip() == str(dump)
    assert not (dumps / "kept" / "s").exists()  # no empty folder that reads as "there was no dump"


def minidump(address: int, *, code: int = 0xC0000005, stamp: int = 7) -> bytes:
    """The head of a dump: an exception at `address`, a system file and the game at 0x140000000."""
    names = [r"C:\Windows\System32\ntdll.dll", r"E:\sandboxes\ai_x\Oblivion64.exe"]
    head = 32 + 2 * 12
    exception = struct.pack("<IIIIQQ", 1, 0, code, 0, 0, address)
    mods_at = head + len(exception)
    texts_at = mods_at + 4 + 108 * len(names)
    mods, texts = struct.pack("<I", len(names)), b""
    for name, base, size in zip(names, (0x7FF000000000, 0x140000000), (0x200000, 0x900000), strict=True):
        mods += struct.pack("<QIIII", base, size, 0, stamp, texts_at + len(texts)).ljust(108, b"\0")
        raw = name.encode("utf-16le")
        texts += struct.pack("<I", len(raw)) + raw + b"\0\0"
    table = struct.pack("<IIIIII", 6, len(exception), head, 4, len(mods), mods_at)
    return struct.pack("<4sIII", b"MDMP", 0, 2, 32).ljust(32, b"\0") + table + exception + mods + texts


def test_a_dump_tells_where_it_crashed(tmp_path: Path) -> None:
    dump = tmp_path / "a.dmp"
    dump.write_bytes(minidump(0x14006B1BC))
    assert crash_place(dump) == {"code": "0xC0000005", "at": "Oblivion64.exe+0x6b1bc", "image": 7,
                                 "exe": r"E:\sandboxes\ai_x\Oblivion64.exe"}
    dump.write_bytes(minidump(0x0))
    assert crash_place(dump)["at"] == "0x0"  # a call through a null pointer is in no file
    dump.write_bytes(b"MDMP")  # cut off while it was written
    assert crash_place(dump) == {} == crash_place(tmp_path / "none.dmp")


def test_the_same_crash_is_kept_a_few_times_only(two_drives) -> None:
    dumps, home = two_drives

    def crash(pid: int, address: int) -> Path:
        dump = dumps / f"Oblivion64.exe.{pid}.dmp"
        dump.write_bytes(minidump(address))
        return keep_dump(dump, "Oblivion64.exe", pid, home.parent.parent / str(pid) / "crash", f"s{pid}")

    for pid in range(SAME_KEPT):
        assert crash(pid, 0x14006B1BC).parent == dumps / "kept" / f"s{pid}"
    assert crash(98, 0x14006B1BC).parent == dumps  # it may rotate, and its session still says where it is
    assert (home.parent.parent / "98" / "crash" / "where.txt").is_file()
    assert crash(99, 0x140390B42).parent == dumps / "kept" / "s99"  # another crash


@pytest.mark.skipif(sys.platform != "win32", reason="the error mode is Windows'")
def test_a_game_started_from_git_bash_has_its_crashes_reported() -> None:
    kernel = ctypes.windll.kernel32
    before = kernel.GetErrorMode()
    try:
        kernel.SetErrorMode(0x3)  # what Git Bash hands on
        report_crashes()
        assert kernel.GetErrorMode() == 0x1
    finally:
        kernel.SetErrorMode(before)
