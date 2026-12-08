from pathlib import Path

from vibqa.crash_dumps import find_crash_dump, is_crash_exit_code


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
