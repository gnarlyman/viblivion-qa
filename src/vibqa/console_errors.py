"""H-136: find failed console references in a run's console log.

A scenario that hard-codes a dynamic ``ff…`` FormID breaks silently when a random leveled spawn
takes that ID first: every command on it fails with ``Invalid reference``, yet the run still
finishes and scores (H-131). This module scans a run's console log for such failures so the run
summary, the WebUI and the comparison list can show them.

Which engine writes what:

* viblivion writes ``Harness.log``; with ``bHarnessConsoleLog`` every console line (``Interface::
  PrintLine``) is appended as ``<time> con: <text>``, and a compiler error continues on the next
  lines without a timestamp.
* Retail's stand-ins write no console text (only ``state.log``, ``input.log``, ``fh.txt``,
  ``dsound.log``), so a Retail run is recorded as not scanned. A ``console.log`` in the same
  format is read if a stand-in ever writes one.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

SCAN_VERSION = 1
CONSOLE_LOG_NAMES = ("Harness.log", "console.log")
MAX_SAMPLES = 5
MAX_REFS = 12

_ENTRY_START = re.compile(r"^\d+\.\d+ ")
_CON_PREFIX = re.compile(r"^\d+\.\d+ (?:pad )?con: ?")

# Console/compiler messages that mean a reference did not resolve. The group is the reference
# text when the message names it, otherwise the function the missing reference was used with.
REF_ERROR_PATTERNS: tuple[tuple[str, re.Pattern[str], bool], ...] = (
    ("invalid_reference", re.compile(r"Invalid reference '([^']*)'"), True),
    ("invalid_object_reference", re.compile(r"Invalid object reference '([^']*)'"), True),
    ("unknown_referenced_object", re.compile(r"Unknown referenced object '([^']*)'"), True),
    (
        "unknown_reference_object",
        re.compile(r"Unknown reference object for function '([^']*)'"),
        False,
    ),
    (
        "reference_not_found",
        re.compile(r"Item '([^']*)' not found for parameter ObjectReferenceID"),
        True,
    ),
    # `<id>.<cmd>` whose id does not resolve is parsed as one unknown command name.
    (
        "reference_command_not_found",
        re.compile(r'Script command "([0-9A-Fa-f]{6,8})\.[A-Za-z_]\w*" not found'),
        True,
    ),
)

# Other script/console errors: counted for context, never flagged.
_SCRIPT_ERROR = re.compile(
    r"Compiled script not saved!|Execution of script .* stopped|Script '[^']*', line \d+:"
)
_DYNAMIC_REF = re.compile(r"^(?:ff|FF)[0-9A-Fa-f]{6}$")


def split_console_entries(text: str) -> list[str]:
    """Console entries of a Harness.log-style text, each with its continuation lines joined by ' | '."""
    entries: list[list[str]] = []
    in_con = False
    for raw in text.splitlines():
        line = raw.rstrip()
        if _ENTRY_START.match(line):
            in_con = bool(_CON_PREFIX.match(line))
            if in_con:
                entries.append([line])
        elif in_con and line.strip():
            entries[-1].append(line.strip())
    return [" | ".join(e) for e in entries]


def scan_console_text(text: str) -> dict[str, Any]:
    """Count failed references and other script errors in one console log text."""
    ref_entries: list[str] = []
    refs: list[str] = []
    kinds: dict[str, int] = {}
    script_entries: list[str] = []
    for entry in split_console_entries(text):
        hit = False
        for kind, pat, names_ref in REF_ERROR_PATTERNS:
            for m in pat.finditer(entry):
                hit = True
                kinds[kind] = kinds.get(kind, 0) + 1
                if names_ref and m.group(1) not in refs:
                    refs.append(m.group(1))
        if hit:
            ref_entries.append(entry)
        elif _SCRIPT_ERROR.search(entry):
            script_entries.append(entry)
    return {
        "ref_error_count": len(ref_entries),
        "ref_error_kinds": kinds,
        "ref_errors": [e[:240] for e in ref_entries[:MAX_SAMPLES]],
        "refs": refs[:MAX_REFS],
        "dynamic_refs": [r for r in refs if _DYNAMIC_REF.match(r)][:MAX_REFS],
        "script_error_count": len(script_entries),
        "script_errors": [e[:240] for e in script_entries[:3]],
    }


def scan_run_dir(run_dir: Path | str | None) -> dict[str, Any]:
    """Scan every console log a run left in its artifact directory."""
    out: dict[str, Any] = {"v": SCAN_VERSION, "scanned": False, "sources": []}
    if not run_dir:
        return out
    base = Path(run_dir)
    texts: list[str] = []
    for name in CONSOLE_LOG_NAMES:
        p = base / name
        if p.is_file():
            try:
                texts.append(p.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
            out["sources"].append(name)
    if not texts:
        out["note"] = "no console log (Retail stand-ins write none)"
        return out
    out["scanned"] = True
    out.update(scan_console_text("\n".join(texts)))
    return out


def ref_error_warning(scan: dict[str, Any]) -> str:
    """A one-line warning for a run with failed references, or ""."""
    n = int(scan.get("ref_error_count") or 0)
    if n <= 0:
        return ""
    first = (scan.get("ref_errors") or [""])[0]
    first = _CON_PREFIX.sub("", first)
    refs = scan.get("refs") or []
    ref_txt = f" ({', '.join(refs[:4])})" if refs else ""
    return f"H-136: {n} failed console reference(s){ref_txt}; first: {first[:160]}"


def console_error_fields(run_dir: Path | str | None) -> dict[str, Any]:
    """Summary fields for a finished run: ``console_errors`` and ``ref_error_warning``."""
    scan = scan_run_dir(run_dir)
    return {"console_errors": scan, "ref_error_warning": ref_error_warning(scan)}


def ref_error_count(summary: dict[str, Any] | None) -> int | None:
    """Failed references recorded in a run summary; None when the run was not scanned."""
    if not isinstance(summary, dict):
        return None
    scan = summary.get("console_errors")
    if not isinstance(scan, dict) or not scan.get("scanned"):
        return None
    return int(scan.get("ref_error_count") or 0)


def scan_runs(runs: list[dict[str, Any]]) -> dict[str, Any]:
    """Scan finished runs' artifact dirs; affected runs plus per-scenario/engine rates."""
    rows: list[dict[str, Any]] = []
    per: dict[tuple[str, str], dict[str, Any]] = {}
    for r in runs:
        if r.get("status") == "running":
            continue
        scan = scan_run_dir(r.get("artifact_dir"))
        r["_console_scan"] = scan  # the caller may store it (backfill)
        key = (str(r.get("scenario_name") or ""), str(r.get("engine_kind") or ""))
        agg = per.setdefault(
            key,
            {"scenario": key[0], "engine": key[1], "runs": 0, "scanned": 0, "affected": 0, "run_ids": []},
        )
        agg["runs"] += 1
        if not scan["scanned"]:
            continue
        agg["scanned"] += 1
        n = int(scan.get("ref_error_count") or 0)
        if n:
            agg["affected"] += 1
            agg["run_ids"].append(int(r["id"]))
            rows.append(
                {
                    "run_id": int(r["id"]),
                    "scenario": key[0],
                    "engine": key[1],
                    "build_id": r.get("build_id"),
                    "status": r.get("status"),
                    "ref_error_count": n,
                    "refs": scan.get("refs") or [],
                    "first": (scan.get("ref_errors") or [""])[0],
                }
            )
    return {
        "affected_runs": rows,
        "per_scenario_engine": sorted(
            per.values(), key=lambda a: (-a["affected"], a["scenario"], a["engine"])
        ),
    }
