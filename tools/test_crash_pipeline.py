"""Unit tests for the hardened crash pipeline: exit codes, build attribution, watchdog, and dispatch."""

from __future__ import annotations

import json
import sqlite3
import struct
from pathlib import Path
from types import SimpleNamespace

from vibqa import crashes
from vibqa.crash_dumps import is_crash_exit_code, pe_image_timestamp
from vibqa.ops import crash_dispatch
from vibqa.ops.store import OpsStore
from vibqa.rt_play.repro_packager import IncidentPackager
from vibqa.rt_play.watchdog import QaWatchdog


def _fake_pe(path: Path, stamp: int) -> None:
    buf = bytearray(0x200)
    buf[0:2] = b"MZ"
    struct.pack_into("<I", buf, 0x3C, 0x80)
    buf[0x80:0x84] = b"PE\0\0"
    struct.pack_into("<I", buf, 0x88, stamp)
    path.write_bytes(bytes(buf))


def _minidump_mod(
    address: int,
    *,
    code: int = 0x40000015,
    stamp: int = 0x6B31EDA2,
    exe_path: str = r"E:\ViblivionQA\sandboxes\ai_lab_test\Oblivion64.exe",
) -> bytes:
    names = [r"C:\Windows\System32\OpenAL32.dll", exe_path]
    head = 32 + 2 * 12
    exception = struct.pack("<IIIIQQ", 1, 0, code, 0, 0, address)
    mods_at = head + len(exception)
    texts_at = mods_at + 4 + 108 * len(names)
    mods, texts = struct.pack("<I", len(names)), b""
    for name, base, size in zip(names, (0x7FFC729F0000, 0x7FF68B2F0000), (0x489000, 0x1379000), strict=True):
        mods += struct.pack("<QIIII", base, size, 0, stamp, texts_at + len(texts)).ljust(108, b"\0")
        raw = name.encode("utf-16le")
        texts += struct.pack("<I", len(raw)) + raw + b"\0\0"
    table = struct.pack("<IIIIII", 6, len(exception), head, 4, len(mods), mods_at)
    return struct.pack("<4sIII", b"MDMP", 0, 2, 32).ljust(32, b"\0") + table + exception + mods + texts


def test_is_crash_exit_code_includes_abort_and_breakpoint() -> None:
    assert is_crash_exit_code(0x40000015)
    assert is_crash_exit_code(0x80000003)
    assert is_crash_exit_code(0xC0000005)
    assert is_crash_exit_code(-1073740940)
    assert not is_crash_exit_code(None)
    assert not is_crash_exit_code(0)
    assert not is_crash_exit_code(1)


def test_of_nobody_attributes_build_by_pe_stamp_and_module_issue(tmp_path: Path) -> None:
    exe = tmp_path / "builds" / "rc4" / "Oblivion64.exe"
    exe.parent.mkdir(parents=True)
    _fake_pe(exe, 0x6B31EDA2)
    assert pe_image_timestamp(exe) == 0x6B31EDA2

    db_path = tmp_path / "vibqa.sqlite"
    con = sqlite3.connect(db_path)
    con.execute("CREATE TABLE builds (id INTEGER, exe_path TEXT)")
    con.execute("INSERT INTO builds VALUES (398, ?)", (str(exe),))
    con.execute(
        "CREATE TABLE runs (id INTEGER, engine_kind TEXT, scenario_name TEXT, build_id INTEGER,"
        " exit_code INTEGER, summary_json TEXT, started_at TEXT)"
    )
    con.commit()
    con.close()

    dumps = tmp_path / "dumps"
    dumps.mkdir()
    dmp = dumps / "Oblivion64.exe.344.dmp"
    dmp.write_bytes(_minidump_mod(0x7FFC729F0000 + 0x27714B, code=0x40000015, stamp=0x6B31EDA2))
    kept_dmp = dumps / "kept" / "ai_lab_old" / "Oblivion64.exe.999.dmp"
    kept_dmp.parent.mkdir(parents=True)
    kept_dmp.write_bytes(_minidump_mod(0x7FFC729F0000 + 0x27714B, code=0x40000015, stamp=0x6B31EDA2))

    issue_page = tmp_path / "docs" / "issues" / "G-209" / "README.md"
    issue_page.parent.mkdir(parents=True)
    issue_page.write_text("OpenAL abort at `OpenAL32.dll+0x27714b`.", encoding="utf-8")

    cfg = SimpleNamespace(artifacts_root=tmp_path, artifacts_dir=tmp_path / "artifacts", db_path=db_path)
    rows = {Path(r["dump"]).name: r for r in crashes.listing(cfg, tmp_path / "docs", dumps)}
    assert rows["Oblivion64.exe.344.dmp"]["build"] == 398
    assert rows["Oblivion64.exe.344.dmp"]["issue"] == "G-209"
    assert rows["Oblivion64.exe.344.dmp"]["state"] == crashes.ROTATES
    assert rows["Oblivion64.exe.344.dmp"]["ours"] is False
    assert rows["Oblivion64.exe.999.dmp"]["build"] == 398
    assert rows["Oblivion64.exe.999.dmp"]["state"] == crashes.KEPT
    assert rows["Oblivion64.exe.999.dmp"]["who"] == "ai_lab_old"


def test_watchdog_handle_process_exit_uses_5arg_keep_dump(tmp_path: Path, monkeypatch) -> None:
    session_dir = tmp_path / "ai_sessions" / "soak_001"
    session_dir.mkdir(parents=True)
    dumps = tmp_path / "dumps"
    dumps.mkdir()
    dmp = dumps / "Oblivion64.exe.7777.dmp"
    dmp.write_bytes(_minidump_mod(0x7FF68B2F0000 + 0x1234, code=0xC0000005))

    class _Rec:
        def __init__(self) -> None:
            self.session_dir = session_dir
            self.session_id = "soak_001"

        def export_clip_mp4(self, _path: Path, max_seconds: float = 60.0) -> bool:
            return False

        def latest_jpeg(self) -> bytes | None:
            return None

        def newest_checkpoint(self):
            return None

        def extract_input_slice(self, _offset: int) -> str:
            return ""

        def note_incident(self) -> None:
            pass

    packager = IncidentPackager(recorder=_Rec(), build_info={"id": 398})
    wd = QaWatchdog(packager=packager, sandbox_dir=tmp_path / "sb", exe_name="Oblivion64.exe")
    wd.attach_process(7777)
    wd.started_epoch = dmp.stat().st_mtime - 5.0
    monkeypatch.setattr(
        "vibqa.rt_play.watchdog.find_crash_dump",
        lambda exe, pid, wait_s=15.0: dmp if (exe, pid) == ("Oblivion64.exe", 7777) else None,
    )
    monkeypatch.delenv("VIBQA_OPS_DB", raising=False)
    rec = wd.handle_process_exit(0xC0000005, None, expected_quit=False)
    assert rec is not None
    assert rec.kind == "crash"
    assert (session_dir / "crash" / "Oblivion64.exe.7777.dmp").is_file()
    assert rec.metadata.get("crash_at") == "Oblivion64.exe+0x1234"


def test_notify_and_enqueue_crash_deduplicates_and_skips_minus_one(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "ops").mkdir()
    (tmp_path / "db").mkdir()
    (tmp_path / "docs" / "issues" / "G-209").mkdir(parents=True)
    (tmp_path / "docs" / "issues" / "G-209" / "README.md").write_text(
        "Abort at OpenAL32.dll+0x27714b.", encoding="utf-8"
    )
    cfg = SimpleNamespace(
        artifacts_root=tmp_path,
        artifacts_dir=tmp_path / "artifacts",
        db_path=tmp_path / "db" / "vibqa.sqlite",
        repo_root=tmp_path,
        web_port=8770,
    )
    sent: list[dict] = []
    monkeypatch.setattr(
        crash_dispatch,
        "send_ops_peer_message",
        lambda _cfg, **kw: sent.append(kw) or {"ok": True},
    )

    skipped = crash_dispatch.notify_and_enqueue_crash(
        cfg, who="V#1", build_id=398, exit_code=0xFFFFFFFF, crash_at="", dump_path=""
    )
    assert skipped["skipped"] is True

    r1 = crash_dispatch.notify_and_enqueue_crash(
        cfg,
        who="ai_lab_1",
        build_id=398,
        exit_code=0x40000015,
        crash_at="OpenAL32.dll+0x27714b",
        dump_path=r"F:\dumps\Oblivion64.exe.1.dmp",
    )
    r2 = crash_dispatch.notify_and_enqueue_crash(
        cfg,
        who="ai_lab_2",
        build_id=398,
        exit_code=0x40000015,
        crash_at="OpenAL32.dll+0x27714b",
        dump_path=r"F:\dumps\Oblivion64.exe.2.dmp",
    )
    assert r1["issue_id"] == "G-209"
    assert r1["work_order_id"] == r2["work_order_id"]
    assert r1["messaged_agy"] is True
    assert r2["messaged_agy"] is False
    assert len(sent) == 1

    store = OpsStore(tmp_path / "db" / "ops.sqlite")
    assert len(store.list_work_orders()) == 1
    assert store.list_work_orders()[0]["hit_count"] == 2
    assert len(store.list_raw_incidents()) == 1
    assert store.list_raw_incidents()[0]["hit_count"] == 2


def test_sync_crashes_preserves_dump_and_skips_repro_runs(tmp_path: Path, monkeypatch) -> None:
    exe = tmp_path / "builds" / "rc4" / "Oblivion64.exe"
    exe.parent.mkdir(parents=True)
    _fake_pe(exe, 0x6B31EDA2)
    (tmp_path / "db").mkdir()
    (tmp_path / "ops").mkdir()
    (tmp_path / "ops" / "certified_build.json").write_text(json.dumps({"build_id": 398}), encoding="utf-8")
    db_path = tmp_path / "db" / "vibqa.sqlite"
    con = sqlite3.connect(db_path)
    con.execute("CREATE TABLE builds (id INTEGER, exe_path TEXT)")
    con.execute("INSERT INTO builds VALUES (398, ?)", (str(exe),))
    con.execute(
        "CREATE TABLE runs (id INTEGER, engine_kind TEXT, scenario_name TEXT, build_id INTEGER,"
        " exit_code INTEGER, summary_json TEXT, started_at TEXT)"
    )
    con.execute(
        "INSERT INTO runs VALUES"
        " (10, 'viblivion', 's_repro_idle_long', 398, 3221225477, ?, '2026-12-28T01:00:00+00:00')",
        (json.dumps({"ini_overrides": {"General:sHarnessConsole": "0.5:repro C:/tmp/r.txt"}}),),
    )
    con.commit()
    con.close()

    dumps = tmp_path / "dumps"
    dumps.mkdir()
    dmp = dumps / "Oblivion64.exe.344.dmp"
    dmp.write_bytes(_minidump_mod(0x7FFC729F0000 + 0x27714B, code=0x40000015, stamp=0x6B31EDA2))

    monkeypatch.setattr(crashes, "local_dump_folder", lambda _exe: dumps)
    monkeypatch.setattr(crash_dispatch, "scan_windows_event1000", lambda hours=24: [])
    cfg = SimpleNamespace(
        artifacts_root=tmp_path,
        artifacts_dir=tmp_path / "artifacts",
        db_path=db_path,
        repo_root=tmp_path,
        web_port=8770,
    )
    res = crash_dispatch.sync_crashes(cfg, keep_unclaimed=True, notify_agy=False)
    assert res["preserved_count"] == 1
    assert res["dispatched_count"] == 1
    assert not dmp.exists()
    assert (dumps / "kept" / "ai_lab_test" / "Oblivion64.exe.344.dmp").is_file()
    store = OpsStore(tmp_path / "db" / "ops.sqlite")
    orders = store.list_work_orders()
    assert len(orders) == 1
    assert orders[0]["payload"]["who"] == "ai_lab_test"
