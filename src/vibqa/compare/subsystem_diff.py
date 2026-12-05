"""Subsystem parity checks: RendererInfo.txt, Harness audio/player stats, and RHI/process stability."""

from __future__ import annotations

import re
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


def parse_harness_audio_and_stats(harness_log_path: Path | None) -> dict[str, Any]:
    """Extract viblivion Harness.log audio health counters and LogPlayerStats milestones."""
    if harness_log_path is None or not harness_log_path.is_file():
        return {
            "available": False,
            "match_pct": None,
            "error_count": 0,
            "counters": {},
            "player_stats": [],
            "console_output": [],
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
    for raw in text.splitlines():
        m_ps = PLAYER_STATS_RE.search(raw)
        if m_ps:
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
        m_con = CONSOLE_OUT_RE.match(raw.strip())
        if m_con:
            msg = m_con.group(2).strip()
            if msg and msg.lower() != "game saved" and len(console_output) < 50:
                console_output.append(f"{m_con.group(1)}s: {msg}")

    if not counters:
        return {
            "available": False,
            "match_pct": None,
            "error_count": 0,
            "counters": {},
            "player_stats": player_stats,
            "console_output": console_output,
            "checks": [],
        }

    err_keys = ("loadfail", "playfail", "musicfail", "backenderr")
    checks = [
        {"name": f"audio.{k}", "value": counters[k], "expected": 0, "passed": counters[k] == 0}
        for k in err_keys
    ]
    error_count = sum(counters[k] for k in err_keys)
    passed_cnt = sum(1 for c in checks if c["passed"])
    match_pct = round(100.0 * passed_cnt / len(checks), 2)
    return {
        "available": True,
        "match_pct": match_pct,
        "error_count": error_count,
        "counters": counters,
        "player_stats": player_stats,
        "console_output": console_output,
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
