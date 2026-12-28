"""Automatic crash triage dispatch, Windows Event 1000 cross-checks, and `vibqa crashes --sync`."""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import sqlite3
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from vibqa import crashes
from vibqa.config import AppConfig
from vibqa.crash_dumps import keep_dump
from vibqa.ops.cli_handlers import send_ops_peer_message
from vibqa.ops.store import OpsStore, certified_build_file, ops_db_path

_PID_RE = re.compile(r"\.(\d+)\.dmp$", re.IGNORECASE)


def _ledger_path(cfg: AppConfig) -> Path:
    return cfg.artifacts_root / "ops" / "crash_notifications.json"


def _load_ledger(path: Path) -> set[str]:
    if not path.is_file():
        return set()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return {str(k) for k in raw.get("notified", [])} if isinstance(raw, dict) else set()
    except (OSError, ValueError):
        return set()


def _save_ledger(path: Path, keys: set[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"notified": sorted(keys)}, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _certified_build_id(cfg: AppConfig) -> int | None:
    cf = certified_build_file(cfg)
    if not cf.is_file():
        return None
    try:
        bid = json.loads(cf.read_text(encoding="utf-8")).get("build_id")
        return int(bid) if isinstance(bid, int) else None
    except (OSError, ValueError, TypeError):
        return None


def _repro_run_ids(cfg: AppConfig) -> set[str]:
    if not cfg.db_path.is_file():
        return set()
    con = sqlite3.connect(f"{cfg.db_path.resolve().as_uri()}?mode=ro", uri=True)
    try:
        rows = con.execute("SELECT id FROM runs WHERE summary_json LIKE '%repro %'").fetchall()
        return {f"V#{r[0]}" for r in rows}
    except sqlite3.Error:
        return set()
    finally:
        con.close()


def notify_and_enqueue_crash(
    cfg: AppConfig,
    *,
    who: str,
    build_id: int | None,
    exit_code: int | None,
    crash_at: str = "",
    dump_path: str = "",
    phase: str = "",
    source: str = "crash-watchdog",
    evidence_path: str = "",
    auto_message_agy: bool = True,
    known_issue: str = "",
) -> dict[str, Any]:
    """Record a crash incident, enqueue a `CRASH_DETECTED` ticket, and message `@agy-lead` once per key."""
    # Ignore generic Python launch failure sentinel (-1) when no dump or fault address exists.
    if (
        exit_code is not None
        and (int(exit_code) & 0xFFFFFFFF) == 0xFFFFFFFF
        and not dump_path
        and not crash_at
    ):
        return {"skipped": True, "reason": "generic_minus_one_without_dump"}

    code_hex = (
        f"0x{int(exit_code) & 0xFFFFFFFF:08X}" if exit_code is not None else (crash_at or "unknown")
    )
    if not known_issue and crash_at:
        docs_dir = cfg.repo_root / "docs"
        if docs_dir.is_dir():
            known_issue = crashes.issues(docs_dir).get(crash_at.casefold(), "")

    btag = str(build_id) if build_id is not None else "unknown"
    dk_sig = (crash_at or code_hex).casefold()
    dedupe_key = f"crash:b{btag}:{dk_sig}"

    issue_suffix = f" ({known_issue})" if known_issue else ""
    phase_txt = f" [{phase}]" if phase else ""
    summary = (
        f"{who} crashed on Build #{btag}{phase_txt}: {code_hex}"
        + (f" at {crash_at}" if crash_at else "")
        + (f". Dump: {dump_path}" if dump_path else "")
    )
    title = f"CRASH on Build #{btag}: {crash_at or code_hex}{issue_suffix}"

    store = OpsStore(ops_db_path(cfg))
    inc = store.record_raw_incident(
        source=source,
        kind="crash",
        summary=summary,
        dedupe_key=dedupe_key,
        session_id=str(who),
        build_id=build_id,
        severity="critical",
        evidence_path=str(evidence_path or dump_path),
        meta={
            "code": code_hex,
            "crash_at": crash_at,
            "dump": dump_path,
            "phase": phase,
            "issue": known_issue,
        },
    )
    wo = store.enqueue_work_order(
        queue="queue:engineering",
        kind="CRASH_DETECTED",
        routing_tag="engine-fix",
        priority=95,
        dedupe_key=dedupe_key,
        issue_id=known_issue,
        title=title,
        summary=summary,
        payload={
            "who": who,
            "build_id": build_id,
            "code": code_hex,
            "crash_at": crash_at,
            "dump_path": dump_path,
            "phase": phase,
            "issue_id": known_issue,
        },
    )

    messaged = False
    if auto_message_agy:
        ledger_file = _ledger_path(cfg)
        seen = _load_ledger(ledger_file)
        if dedupe_key not in seen:
            sender = source if source and source.lstrip("@").lower() != "agy-lead" else "crash-watchdog"
            body = (
                f"Auto-detected crash on Build #{btag}{issue_suffix}: `{code_hex}`"
                + (f" at `{crash_at}`" if crash_at else "")
                + f" in `{who}`{phase_txt}.\n"
                + (f"Dump: `{dump_path}`\n" if dump_path else "")
                + f"Ticket #{wo['id']} queued on `queue:engineering` (`{dedupe_key}`)."
            )
            try:
                send_ops_peer_message(cfg, target_lead="agy-lead", sender=sender, text=body)
                seen.add(dedupe_key)
                _save_ledger(ledger_file, seen)
                messaged = True
            except Exception:
                messaged = False

    return {
        "skipped": False,
        "dedupe_key": dedupe_key,
        "incident_id": inc["id"],
        "work_order_id": wo["id"],
        "issue_id": known_issue,
        "messaged_agy": messaged,
    }


def scan_windows_event1000(hours: int = 24) -> list[dict[str, Any]]:
    """Query Windows Application Event Log ID 1000 entries for Oblivion64.exe."""
    if os.name != "nt":
        return []
    cutoff = dt.datetime.now(dt.UTC) - dt.timedelta(hours=max(1, int(hours)))
    try:
        proc = subprocess.run(
            ["wevtutil", "qe", "Application", "/q:*[System[(EventID=1000)]]", "/f:xml", "/c:50", "/rd:true"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return []
    except Exception:
        return []

    wrapped = f"<Events>{proc.stdout}</Events>"
    try:
        root = ET.fromstring(wrapped)
    except ET.ParseError:
        return []

    ns = {"e": "http://schemas.microsoft.com/win/2004/08/events/event"}
    out: list[dict[str, Any]] = []
    for ev in root.findall("e:Event", ns):
        sys_el = ev.find("e:System", ns)
        tc_el = sys_el.find("e:TimeCreated", ns) if sys_el is not None else None
        sys_time = tc_el.attrib.get("SystemTime", "") if tc_el is not None else ""
        if not sys_time:
            continue
        try:
            ts = dt.datetime.fromisoformat(sys_time.replace("Z", "+00:00"))
        except ValueError:
            continue
        if ts < cutoff:
            continue
        data_vals: list[str] = []
        data_map: dict[str, str] = {}
        evdata = ev.find("e:EventData", ns)
        if evdata is not None:
            for d in evdata.findall("e:Data", ns):
                txt = (d.text or "").strip()
                data_vals.append(txt)
                if "Name" in d.attrib:
                    data_map[d.attrib["Name"]] = txt
        app_name = data_map.get("AppName") or (data_vals[0] if len(data_vals) > 0 else "")
        if "oblivion64" not in app_name.lower():
            continue
        mod_name = data_map.get("ModuleName") or (data_vals[3] if len(data_vals) > 3 else "")
        exc_code = data_map.get("ExceptionCode") or (data_vals[6] if len(data_vals) > 6 else "")
        fault_off = data_map.get("FaultingOffset") or (data_vals[7] if len(data_vals) > 7 else "")
        raw_pid = data_map.get("ProcessId") or (data_vals[8] if len(data_vals) > 8 else "")
        try:
            pid = int(raw_pid, 16) if raw_pid.lower().startswith("0x") else int(raw_pid)
        except ValueError:
            pid = 0
        raw_stamp = data_map.get("AppTimeStamp") or (data_vals[2] if len(data_vals) > 2 else "")
        out.append({
            "time": ts.isoformat(),
            "epoch": ts.timestamp(),
            "pid": pid,
            "stamp": raw_stamp,
            "module": mod_name,
            "offset": fault_off,
            "code": f"0x{exc_code}" if exc_code and not exc_code.lower().startswith("0x") else exc_code,
        })
    return out


def sync_crashes(
    cfg: AppConfig,
    *,
    min_build_id: int | None = None,
    keep_unclaimed: bool = True,
    notify_agy: bool = False,
) -> dict[str, Any]:
    """Preserve unclaimed rotating dumps, enqueue missing CRASH_DETECTED tickets, and check Event 1000."""
    target_min = min_build_id if min_build_id is not None else (_certified_build_id(cfg) or 0)
    rows = crashes.listing(cfg, cfg.repo_root / "docs")
    repro_ids = _repro_run_ids(cfg)

    preserved: list[str] = []
    dispatched: list[dict[str, Any]] = []
    for row in rows:
        bid = row.get("build")
        if target_min > 0 and (bid is None or int(bid) < target_min):
            continue
        if keep_unclaimed and row.get("state") == crashes.ROTATES and row.get("dump"):
            dp = Path(row["dump"])
            m = _PID_RE.search(dp.name)
            if dp.is_file() and m:
                pid = int(m.group(1))
                owner = str(row.get("who") or f"pid_{pid}")
                kept_dir = dp.parent / "kept" / owner
                moved = keep_dump(dp, "Oblivion64.exe", pid, kept_dir, owner)
                if moved != dp:
                    row["dump"] = str(moved)
                    row["state"] = crashes.KEPT
                    preserved.append(str(moved))
        if row.get("who") in repro_ids:
            continue
        code_val: int | None = None
        raw_code = str(row.get("code") or "")
        if raw_code.lower().startswith("0x"):
            try:
                code_val = int(raw_code, 16)
            except ValueError:
                code_val = None
        res = notify_and_enqueue_crash(
            cfg,
            who=str(row.get("who") or "unknown"),
            build_id=int(bid) if isinstance(bid, int) else None,
            exit_code=code_val,
            crash_at=str(row.get("at") or ""),
            dump_path=str(row.get("dump") or ""),
            phase=str(row.get("phase") or ""),
            source="crash-sync",
            evidence_path=str(row.get("dump") or ""),
            auto_message_agy=notify_agy,
            known_issue=str(row.get("issue") or ""),
        )
        if not res.get("skipped"):
            dispatched.append(res)

    events = scan_windows_event1000(hours=24)
    unmatched: list[dict[str, Any]] = []
    for ev in events:
        ev_pid = int(ev.get("pid") or 0)
        ev_epoch = float(ev.get("epoch") or 0.0)
        matched = False
        for row in rows:
            dump_name = Path(str(row.get("dump") or "")).name
            if (
                ev_pid
                and f".{ev_pid}.dmp" in dump_name
                and abs(float(row.get("when") or 0.0) - ev_epoch) <= 120.0
            ):
                matched = True
                break
        if not matched:
            unmatched.append(ev)

    return {
        "min_build_id": target_min,
        "preserved_count": len(preserved),
        "preserved": preserved,
        "dispatched_count": len(dispatched),
        "event1000_checked": len(events),
        "unmatched_event1000": unmatched,
    }
