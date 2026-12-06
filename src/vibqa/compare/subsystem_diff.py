"""Subsystem parity checks: RendererInfo.txt, Harness audio/player stats, and RHI/process stability."""

from __future__ import annotations

import difflib
import json
import math
import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any

RENDERER_COMPARE_KEYS: tuple[str, ...] = (
    "RenderPath",
    "PSversion",
    "VSversion",
    "VStarget",
    "PStarget",
    "PS2xtarget",
    "maxPS20inst",
    "3.0 Shaders",
    "Image space effects",
    "Nonpowerof2textures",
    "FP16ARGB blending",
    "FP16ARGB filtering",
    "High dynamic range",
    "Bloom lighting",
    "Refraction",
    "2.0 hair",
    "SLI mode",
    "Water shader",
    "Water reflections",
    "Water displacement",
    "Water high res",
    "Multisample Type",
    "Shader Package",
)

AUDIO_LINE_RE = re.compile(
    r"audio created (\d+) loadfail (\d+) played (\d+) playfail (\d+) "
    r"voices (\d+) music (\d+) musicfail (\d+) backenderr (\d+)"
)
PLAYER_STATS_RE = re.compile(
    r"player:\s+run speed ([+-]?\d+(?:\.\d+)?)\s+walk ([+-]?\d+(?:\.\d+)?)\s+"
    r"magic effectiveness ([+-]?\d+(?:\.\d+)?)"
)
CONSOLE_OUT_RE = re.compile(r"^(\d+(?:\.\d+)?)\s+con:\s*(.+)$")
NONZERO_FAILED_RE = re.compile(r"\b([1-9]\d*)\s+failed\b", re.IGNORECASE)
TIMESTAMP_PREFIX_RE = re.compile(r"^\d+(?:\.\d+)?\s+")
CONSOLE_OUTPUT_FMT_RE = re.compile(r"^\d+(?:\.\d+)?s:\s*(.+)$")
CONSOLE_BARE_PREFIX_RE = re.compile(r"^con:\s*(.+)$", re.IGNORECASE)
CONSOLE_ERROR_SUBSTRINGS: tuple[str, ...] = (
    "missing parameter",
    "compiled script not saved",
    "you cannot save right now",
    "bye.",
)
PLAYER_STAT_FIELDS: tuple[str, ...] = (
    "run_speed",
    "walk_speed",
    "magic_effectiveness",
)
_NON_DETERMINISTIC_CONSOLE_QUERIES: frozenset[str] = frozenset(
    {
        "getrandompercent",
        "getcurrenttime",
        "getsecondspassed",
        "getdistance",
        "getfps",
        "getframerate",
    }
)
_CONSOLE_ARROW_ASSERTION_RE = re.compile(
    r"^(?P<key>(?:GameSetting\s+\S+|Has\s*Magic\s*Effect|Is\s*Spell\s*Target|"
    r"Is\s*Essential|Is\s*Actor|Is\s*Guard|Is\s*XBox|Is\s*ActionRef|"
    r"Same(?:Faction|Race|Sex)|Get[A-Za-z0-9_ ]*))\s*>>\s*(?P<val>.+)$",
    re.IGNORECASE,
)
_CONSOLE_STATUS_ASSERTION_RE = re.compile(
    r"^(?:God Mode (?:enabled|disabled)\.|"
    r"(?:Player (?:Infamy|Fame) is|Dead Count:|GetIsAlerted:|GetIsBirthsign is)\s*"
    r"[+-]?\d+(?:\.\d+)?)$",
    re.IGNORECASE,
)


def parse_renderer_info(path: Path) -> dict[str, str]:
    """Parse Oblivion RendererInfo.txt key : value lines."""
    out: dict[str, str] = {}
    if not path.is_file():
        return out
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if ":" not in raw:
            continue
        k, v = raw.split(":", 1)
        key = k.strip()
        val = v.strip()
        if key:
            out[key] = val
    return out


def compare_renderer_info(ref_path: Path | None, cand_path: Path | None) -> dict[str, Any]:
    """Compare comparable RendererInfo capabilities across Retail and viblivion."""
    if ref_path is None or cand_path is None or not ref_path.is_file() or not cand_path.is_file():
        return {
            "comparable": False,
            "match_pct": None,
            "matched_keys": 0,
            "total_keys": 0,
            "items": [],
            "diffs": [],
            "excluded_keys": ["GPU driver DLL (nvldumd.dll vs nvldumdx.dll)"],
        }

    ref_kv = parse_renderer_info(ref_path)
    cand_kv = parse_renderer_info(cand_path)
    items: list[dict[str, Any]] = []
    diffs: list[dict[str, Any]] = []
    matched = 0

    keys = [k for k in RENDERER_COMPARE_KEYS if k in ref_kv or k in cand_kv]
    for k in keys:
        rv = ref_kv.get(k)
        cv = cand_kv.get(k)
        ok = rv is not None and cv is not None and rv.strip().lower() == cv.strip().lower()
        if ok:
            matched += 1
        else:
            diffs.append({"key": k, "ref": rv, "cand": cv})
        items.append({"key": k, "ref": rv, "cand": cv, "match": ok})

    total = len(keys)
    pct = round(100.0 * matched / total, 2) if total else None
    return {
        "comparable": total > 0,
        "match_pct": pct,
        "matched_keys": matched,
        "total_keys": total,
        "items": items,
        "diffs": diffs,
        "excluded_keys": ["GPU driver DLL (nvldumd.dll vs nvldumdx.dll)"],
    }


def _read_audio_probe_context(
    harness_log_path: Path,
    harness_text: str,
    scenario_name: str | None,
) -> tuple[str | None, str]:
    """Read optional sibling manifest/shim context to verify documented missing-BSA voice probes."""
    resolved_scenario = scenario_name
    combined_parts = [harness_text.lower()]
    art_dir = harness_log_path.parent
    manifest_path = art_dir / "manifest.json"
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8", errors="replace"))
            if isinstance(manifest, dict):
                if resolved_scenario is None and isinstance(manifest.get("scenario_name"), str):
                    resolved_scenario = manifest["scenario_name"]
                ov = manifest.get("harness_overrides")
                if isinstance(ov, dict):
                    sc = ov.get("General:sHarnessConsole")
                    if isinstance(sc, str) and sc:
                        combined_parts.append(sc.lower())
        except (OSError, ValueError):
            pass
    shim_log_path = art_dir / "shim.log"
    if shim_log_path.is_file():
        try:
            combined_parts.append(shim_log_path.read_text(encoding="utf-8", errors="replace").lower())
        except OSError:
            pass
    return resolved_scenario, "\n".join(combined_parts)


def _detect_expected_voice_loadfails(
    *,
    harness_log_path: Path,
    harness_text: str,
    counters: dict[str, int],
    scenario_name: str | None,
) -> tuple[int, list[str]]:
    """Count expected vanilla missing-BSA optional voice probes (identical in Retail)."""
    raw_loadfail = int(counters.get("loadfail") or 0)
    if raw_loadfail <= 0 or int(counters.get("created") or 0) <= 0:
        return 0, []

    resolved_scenario, combined = _read_audio_probe_context(
        harness_log_path, harness_text, scenario_name
    )
    allowed = 0
    reasons: list[str] = []

    if (
        "the npc will speak the sound now." in combined
        or "speaksound uimenuok" in combined
    ):
        allowed += 1
        reasons.append("SpeakSound UIMenuOK missing vanilla BSA voice")

    if (
        "playsound3d 0017d406" in combined
        or resolved_scenario == "s_render_debug_cmds"
    ):
        allowed += 1
        reasons.append("PlaySound3D 0017D406 missing vanilla BSA probe")

    if int(counters.get("voices") or 0) >= 1 and (
        "000281a3" in combined
        or "000281b2" in combined
        or "testdenyiir" in combined
        or resolved_scenario
        in ("s_wave2_services_progression_ui", "s_wave3_persuasion_alchemy_crafting")
    ):
        allowed += 1
        reasons.append("TestDenyiir (000281A3/000281B2) missing vanilla BSA voice")

    return min(raw_loadfail, allowed), reasons


def parse_harness_audio_and_stats(
    harness_log_path: Path | None,
    *,
    scenario_name: str | None = None,
) -> dict[str, Any]:
    """Extract viblivion Harness.log audio health counters and LogPlayerStats milestones."""
    if harness_log_path is None or not harness_log_path.is_file():
        return {
            "available": False,
            "match_pct": None,
            "error_count": 0,
            "raw_error_count": 0,
            "expected_loadfail": 0,
            "unexpected_loadfail": 0,
            "expected_loadfail_reasons": [],
            "counters": {},
            "player_stats": [],
            "player_stats_count": 0,
            "console_output": [],
            "console_errors": [],
            "checks": [],
        }

    text = harness_log_path.read_text(encoding="utf-8", errors="replace")
    counters: dict[str, int] = {}
    for m in AUDIO_LINE_RE.finditer(text):
        counters = {
            "created": int(m.group(1)),
            "loadfail": int(m.group(2)),
            "played": int(m.group(3)),
            "playfail": int(m.group(4)),
            "voices": int(m.group(5)),
            "music": int(m.group(6)),
            "musicfail": int(m.group(7)),
            "backenderr": int(m.group(8)),
        }

    player_stats: list[dict[str, Any]] = []
    console_output: list[str] = []
    console_errors: list[str] = []
    last_con_ts: str | None = None
    for raw in text.splitlines():
        m_ps = PLAYER_STATS_RE.search(raw)
        if m_ps:
            last_con_ts = None
            parts = raw.split(None, 1)
            player_stats.append(
                {
                    "timestamp": parts[0] if parts else "",
                    "run_speed": float(m_ps.group(1)),
                    "walk_speed": float(m_ps.group(2)),
                    "magic_effectiveness": float(m_ps.group(3)),
                }
            )
            continue
        stripped = raw.strip()
        m_con = CONSOLE_OUT_RE.match(stripped)
        if m_con:
            ts = m_con.group(1)
            msg = m_con.group(2).strip()
            last_con_ts = ts
            if msg and msg.lower() != "game saved":
                formatted = f"{ts}s: {msg}"
                if len(console_output) < 50:
                    console_output.append(formatted)
                low = msg.lower()
                if any(sub in low for sub in CONSOLE_ERROR_SUBSTRINGS) and len(console_errors) < 50:
                    console_errors.append(formatted)
            continue
        if last_con_ts is not None and stripped and not TIMESTAMP_PREFIX_RE.match(stripped):
            if "compiled script not saved" in stripped.lower() and len(console_errors) < 50:
                console_errors.append(f"{last_con_ts}s: {stripped}")
        else:
            last_con_ts = None

    if not counters:
        return {
            "available": False,
            "match_pct": None,
            "error_count": 0,
            "raw_error_count": 0,
            "expected_loadfail": 0,
            "unexpected_loadfail": 0,
            "expected_loadfail_reasons": [],
            "counters": {},
            "player_stats": player_stats,
            "player_stats_count": len(player_stats),
            "console_output": console_output,
            "console_errors": console_errors,
            "checks": [],
        }

    raw_loadfail = counters["loadfail"]
    expected_loadfail, probe_reasons = _detect_expected_voice_loadfails(
        harness_log_path=harness_log_path,
        harness_text=text,
        counters=counters,
        scenario_name=scenario_name,
    )
    unexpected_loadfail = raw_loadfail - expected_loadfail

    loadfail_check: dict[str, Any] = {
        "name": "audio.loadfail",
        "value": unexpected_loadfail,
        "raw_value": raw_loadfail,
        "expected_optional": expected_loadfail,
        "expected": 0,
        "passed": unexpected_loadfail == 0,
    }
    if probe_reasons:
        loadfail_check["reasons"] = probe_reasons

    strict_keys = ("playfail", "musicfail", "backenderr")
    checks = [
        loadfail_check,
        *(
            {"name": f"audio.{k}", "value": counters[k], "expected": 0, "passed": counters[k] == 0}
            for k in strict_keys
        ),
    ]
    error_count = unexpected_loadfail + sum(counters[k] for k in strict_keys)
    raw_error_count = raw_loadfail + sum(counters[k] for k in strict_keys)
    passed_cnt = sum(1 for c in checks if c["passed"])
    match_pct = round(100.0 * passed_cnt / len(checks), 2)
    return {
        "available": True,
        "match_pct": match_pct,
        "error_count": error_count,
        "raw_error_count": raw_error_count,
        "expected_loadfail": expected_loadfail,
        "unexpected_loadfail": unexpected_loadfail,
        "expected_loadfail_reasons": probe_reasons,
        "counters": counters,
        "player_stats": player_stats,
        "player_stats_count": len(player_stats),
        "console_output": console_output,
        "console_errors": console_errors,
        "checks": checks,
    }


def _scan_rhi_log_errors(path: Path | None) -> tuple[int, list[str], dict[str, str]]:
    if path is None or not path.is_file():
        return 0, [], {}
    errors: list[str] = []
    summary: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line:
            continue
        low = line.lower()
        if "vulkan: gpu " in low:
            summary["gpu"] = line.split("Vulkan:", 1)[-1].strip()
        elif "vulkan: swapchain " in low and "recreate" not in low:
            summary["swapchain"] = line.split("Vulkan:", 1)[-1].strip()
        elif "vulkan: memory (peak):" in low:
            summary["peak_memory"] = line.split("Vulkan:", 1)[-1].strip()

        if (
            "vuid-" in low
            or "error" in low
            or "assert" in low
            or "device lost" in low
            or "out of memory" in low
        ):
            errors.append(line)
        else:
            m_fail = NONZERO_FAILED_RE.search(line)
            if m_fail and int(m_fail.group(1)) > 0:
                errors.append(line)
    return len(errors), errors[:20], summary


def _scan_vk_validation_errors(path: Path | None) -> tuple[int, list[str]]:
    if path is None or not path.is_file():
        return 0, []
    errors: list[str] = []
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line:
            continue
        low = line.lower()
        if "vuid-" in low or "error" in low or "validation error" in low:
            errors.append(line)
    return len(errors), errors[:20]


def evaluate_stability_and_rhi(
    base_run: dict[str, Any],
    cand_run: dict[str, Any],
    rhi_log_path: Path | None = None,
    vk_val_path: Path | None = None,
) -> dict[str, Any]:
    """Evaluate process exit, premise, host cleanliness, and Vulkan RHI/validation error logs."""
    rhi_err_cnt, rhi_errs, rhi_summary = _scan_rhi_log_errors(rhi_log_path)
    vk_err_cnt, vk_errs = _scan_vk_validation_errors(vk_val_path)

    checks: list[dict[str, Any]] = [
        {
            "name": "retail.status",
            "passed": base_run.get("status") == "ok" and base_run.get("exit_code") in (0, None),
            "detail": f"status={base_run.get('status')}, exit={base_run.get('exit_code')}",
        },
        {
            "name": "retail.premise_and_host",
            "passed": bool(base_run.get("premise_ok")) and bool(base_run.get("host_clean", True)),
            "detail": f"premise={base_run.get('premise_ok')}, host_clean={base_run.get('host_clean', True)}",
        },
        {
            "name": "viblivion.status",
            "passed": cand_run.get("status") == "ok" and cand_run.get("exit_code") in (0, None),
            "detail": f"status={cand_run.get('status')}, exit={cand_run.get('exit_code')}",
        },
        {
            "name": "viblivion.premise_and_host",
            "passed": bool(cand_run.get("premise_ok")) and bool(cand_run.get("host_clean", True)),
            "detail": f"premise={cand_run.get('premise_ok')}, host_clean={cand_run.get('host_clean', True)}",
        },
        {
            "name": "viblivion.rhi_log",
            "passed": rhi_err_cnt == 0,
            "detail": (
                f"{rhi_err_cnt} errors"
                + (" (present)" if rhi_log_path and rhi_log_path.is_file() else " (no log)")
            ),
        },
        {
            "name": "viblivion.vk_validation",
            "passed": vk_err_cnt == 0,
            "detail": f"{vk_err_cnt} validation errors",
        },
    ]
    passed = sum(1 for c in checks if c["passed"])
    match_pct = round(100.0 * passed / len(checks), 2)
    return {
        "match_pct": match_pct,
        "hard_gate_ok": passed == len(checks),
        "failed_count": len(checks) - passed,
        "rhi_error_count": rhi_err_cnt,
        "vk_error_count": vk_err_cnt,
        "rhi_errors": rhi_errs,
        "vk_errors": vk_errs,
        "rhi_summary": rhi_summary,
        "checks": checks,
    }


def _normalize_player_stats_input(stats: Any) -> list[dict[str, Any]]:
    """Normalize dict/list/text/Path inputs into a list of player_stats milestone dicts."""
    if stats is None:
        return []
    if isinstance(stats, Path):
        if not stats.is_file():
            return []
        return _normalize_player_stats_input(stats.read_text(encoding="utf-8", errors="replace"))
    if isinstance(stats, str):
        parsed: list[dict[str, Any]] = []
        for raw in stats.splitlines():
            m_ps = PLAYER_STATS_RE.search(raw)
            if m_ps:
                parts = raw.split(None, 1)
                parsed.append(
                    {
                        "timestamp": parts[0] if parts else "",
                        "run_speed": float(m_ps.group(1)),
                        "walk_speed": float(m_ps.group(2)),
                        "magic_effectiveness": float(m_ps.group(3)),
                    }
                )
        return parsed
    if isinstance(stats, dict):
        nested = stats.get("player_stats")
        if isinstance(nested, list):
            return [dict(item) for item in nested if isinstance(item, dict)]
        if any(k in stats for k in PLAYER_STAT_FIELDS):
            return [dict(stats)]
        return []
    if isinstance(stats, Iterable):
        out: list[dict[str, Any]] = []
        for item in stats:
            if isinstance(item, dict):
                out.append(dict(item))
            elif isinstance(item, str):
                out.extend(_normalize_player_stats_input(item))
        return out
    return []


def compare_player_stats(
    ref_stats: Any,
    cand_stats: Any,
    tol: float = 1e-3,
) -> dict[str, Any]:
    """Compare player_stats milestones (run_speed, walk_speed, magic_effectiveness) side-by-side."""
    tol_f = max(0.0, float(tol))
    ref_list = _normalize_player_stats_input(ref_stats)
    cand_list = _normalize_player_stats_input(cand_stats)
    ref_cnt = len(ref_list)
    cand_cnt = len(cand_list)

    if ref_cnt == 0 and cand_cnt == 0:
        return {
            "comparable": False,
            "match": True,
            "match_pct": None,
            "tol": tol_f,
            "ref_count": 0,
            "cand_count": 0,
            "count_mismatch": False,
            "matched_samples": 0,
            "total_samples": 0,
            "matched_fields": 0,
            "total_fields": 0,
            "samples": [],
            "diffs": [],
            "field_diffs": [],
        }

    max_len = max(ref_cnt, cand_cnt)
    count_mismatch = ref_cnt != cand_cnt
    samples: list[dict[str, Any]] = []
    field_diffs: list[dict[str, Any]] = []

    for idx in range(max_len):
        r_item = ref_list[idx] if idx < ref_cnt else None
        c_item = cand_list[idx] if idx < cand_cnt else None
        r_ts = r_item.get("timestamp") if r_item is not None else None
        c_ts = c_item.get("timestamp") if c_item is not None else None
        fields_cmp: dict[str, dict[str, Any]] = {}
        sample_ok = True

        for fname in PLAYER_STAT_FIELDS:
            r_raw = r_item.get(fname) if r_item is not None else None
            c_raw = c_item.get(fname) if c_item is not None else None
            r_val = float(r_raw) if isinstance(r_raw, (int, float)) and not isinstance(r_raw, bool) else None
            c_val = float(c_raw) if isinstance(c_raw, (int, float)) and not isinstance(c_raw, bool) else None

            if (
                r_val is not None
                and c_val is not None
                and math.isfinite(r_val)
                and math.isfinite(c_val)
            ):
                delta = c_val - r_val
                abs_delta = abs(delta)
                ok = abs_delta <= tol_f
                delta_out: float | None = round(delta, 6)
                abs_delta_out: float | None = round(abs_delta, 6)
            else:
                ok = False
                delta_out = None
                abs_delta_out = None

            fields_cmp[fname] = {
                "ref": r_val,
                "cand": c_val,
                "delta": delta_out,
                "abs_delta": abs_delta_out,
                "match": ok,
            }
            if not ok:
                sample_ok = False
                field_diffs.append(
                    {
                        "index": idx,
                        "field": fname,
                        "ref": r_val,
                        "cand": c_val,
                        "delta": delta_out,
                        "abs_delta": abs_delta_out,
                        "tol": tol_f,
                        "ref_timestamp": r_ts,
                        "cand_timestamp": c_ts,
                    }
                )

        samples.append(
            {
                "index": idx,
                "ref_timestamp": r_ts,
                "cand_timestamp": c_ts,
                "match": sample_ok,
                "fields": fields_cmp,
            }
        )

    total_fields = max_len * len(PLAYER_STAT_FIELDS)
    matched_fields = total_fields - len(field_diffs)
    matched_samples = sum(1 for s in samples if s["match"])
    comparable = ref_cnt > 0 and cand_cnt > 0
    match_pct = round(100.0 * matched_fields / total_fields, 2) if total_fields > 0 else None

    return {
        "comparable": comparable,
        "match": len(field_diffs) == 0 and not count_mismatch,
        "match_pct": match_pct,
        "tol": tol_f,
        "ref_count": ref_cnt,
        "cand_count": cand_cnt,
        "count_mismatch": count_mismatch,
        "matched_samples": matched_samples,
        "total_samples": max_len,
        "matched_fields": matched_fields,
        "total_fields": total_fields,
        "samples": samples,
        "diffs": field_diffs,
        "field_diffs": field_diffs,
    }


def _iter_raw_lines(lines_input: Iterable[str] | str | Path | None) -> list[str]:
    if lines_input is None:
        return []
    if isinstance(lines_input, Path):
        if not lines_input.is_file():
            return []
        return lines_input.read_text(encoding="utf-8", errors="replace").splitlines()
    if isinstance(lines_input, str):
        return lines_input.splitlines()
    return [str(line) for line in lines_input]


def _extract_deterministic_assertion(raw_line: str) -> str | None:
    """Strip Harness timestamps/con: prefixes and return canonical assertion text or None for chatter."""
    stripped = raw_line.strip()
    if not stripped:
        return None

    m_con = CONSOLE_OUT_RE.match(stripped)
    if m_con:
        msg = m_con.group(2).strip()
    else:
        m_fmt = CONSOLE_OUTPUT_FMT_RE.match(stripped)
        if m_fmt:
            msg = m_fmt.group(1).strip()
        else:
            m_bare = CONSOLE_BARE_PREFIX_RE.match(stripped)
            if m_bare:
                msg = m_bare.group(1).strip()
            else:
                msg = TIMESTAMP_PREFIX_RE.sub("", stripped).strip()

    msg = " ".join(msg.split())
    if not msg:
        return None

    m_arrow = _CONSOLE_ARROW_ASSERTION_RE.match(msg)
    if m_arrow:
        key_norm = " ".join(m_arrow.group("key").split()).lower()
        if key_norm in _NON_DETERMINISTIC_CONSOLE_QUERIES:
            return None
        return msg

    if _CONSOLE_STATUS_ASSERTION_RE.match(msg):
        return msg

    return None


def _parse_assertion_key_value(assertion: str) -> tuple[str, str | None, float | None]:
    if ">>" in assertion:
        lhs, rhs = assertion.split(">>", 1)
        key = lhs.strip()
        val_str = rhs.strip()
        try:
            num = float(val_str)
            val_num: float | None = num if math.isfinite(num) else None
        except ValueError:
            val_num = None
        return key, val_str, val_num
    low = assertion.lower()
    if low.startswith("god mode "):
        return "God Mode", assertion[len("God Mode ") :].strip(), None
    if ":" in assertion:
        lhs, rhs = assertion.split(":", 1)
        return lhs.strip(), rhs.strip(), None
    return assertion, None, None


def compare_console_assertions(
    ref_lines: Iterable[str] | str | Path | None,
    cand_lines: Iterable[str] | str | Path | None,
) -> dict[str, Any]:
    """Extract and diff deterministic console assertions, ignoring timestamps and benign chatter."""
    raw_ref = _iter_raw_lines(ref_lines)
    raw_cand = _iter_raw_lines(cand_lines)

    ref_assertions: list[str] = []
    for ln in raw_ref:
        ext = _extract_deterministic_assertion(ln)
        if ext is not None:
            ref_assertions.append(ext)

    cand_assertions: list[str] = []
    for ln in raw_cand:
        ext = _extract_deterministic_assertion(ln)
        if ext is not None:
            cand_assertions.append(ext)

    ignored_ref = len(raw_ref) - len(ref_assertions)
    ignored_cand = len(raw_cand) - len(cand_assertions)

    if not ref_assertions and not cand_assertions:
        return {
            "comparable": False,
            "match": True,
            "match_pct": None,
            "matched_count": 0,
            "total_count": 0,
            "ref_count": 0,
            "cand_count": 0,
            "ignored_ref_count": ignored_ref,
            "ignored_cand_count": ignored_cand,
            "ref_assertions": [],
            "cand_assertions": [],
            "diffs": [],
        }

    matcher = difflib.SequenceMatcher(None, ref_assertions, cand_assertions, autojunk=False)
    matched_count = 0
    total_count = 0
    diffs: list[dict[str, Any]] = []

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            span = i2 - i1
            matched_count += span
            total_count += span
            continue

        r_slice = ref_assertions[i1:i2]
        c_slice = cand_assertions[j1:j2]
        paired = min(len(r_slice), len(c_slice)) if tag == "replace" else 0
        for offset in range(paired):
            r_txt = r_slice[offset]
            c_txt = c_slice[offset]
            r_key, _, r_num = _parse_assertion_key_value(r_txt)
            _, _, c_num = _parse_assertion_key_value(c_txt)
            diffs.append(
                {
                    "kind": "mismatch",
                    "key": r_key,
                    "ref_index": i1 + offset,
                    "cand_index": j1 + offset,
                    "ref": r_txt,
                    "cand": c_txt,
                    "ref_value": r_num,
                    "cand_value": c_num,
                }
            )
            total_count += 1

        for offset in range(paired, len(r_slice)):
            r_txt = r_slice[offset]
            r_key, _, r_num = _parse_assertion_key_value(r_txt)
            diffs.append(
                {
                    "kind": "missing",
                    "key": r_key,
                    "ref_index": i1 + offset,
                    "cand_index": None,
                    "ref": r_txt,
                    "cand": None,
                    "ref_value": r_num,
                    "cand_value": None,
                }
            )
            total_count += 1

        for offset in range(paired, len(c_slice)):
            c_txt = c_slice[offset]
            c_key, _, c_num = _parse_assertion_key_value(c_txt)
            diffs.append(
                {
                    "kind": "extra",
                    "key": c_key,
                    "ref_index": None,
                    "cand_index": j1 + offset,
                    "ref": None,
                    "cand": c_txt,
                    "ref_value": None,
                    "cand_value": c_num,
                }
            )
            total_count += 1

    match_pct = round(100.0 * matched_count / total_count, 2) if total_count > 0 else None
    return {
        "comparable": total_count > 0,
        "match": len(diffs) == 0,
        "match_pct": match_pct,
        "matched_count": matched_count,
        "total_count": total_count,
        "ref_count": len(ref_assertions),
        "cand_count": len(cand_assertions),
        "ignored_ref_count": ignored_ref,
        "ignored_cand_count": ignored_cand,
        "ref_assertions": ref_assertions,
        "cand_assertions": cand_assertions,
        "diffs": diffs,
    }
