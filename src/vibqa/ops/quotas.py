"""Live 5-pool multi-provider quota monitor, circuit-breaker routing, and bridge/stack telemetry."""

from __future__ import annotations

import ctypes
import json
import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

DEFAULT_QUOTA_SCRIPT = Path(r"C:\Users\mschon\repos\oblivion-host\tools\ui\quota_monitor.py")
DEFAULT_QUOTA_DATA_DIR = Path(r"C:\Users\mschon\repos\oblivion-host\data\ui")
DEFAULT_BRIDGE_STATE_DIR = Path.home() / ".local" / "share" / "multi-agent-bridge"
DEFAULT_BRIDGE_DIAG_SCRIPT = Path(r"C:\Users\mschon\plugins\multi-agent-bridge\scripts\diagnostics.mjs")
DEFAULT_AGY_CLI_SERVER_JSON = Path.home() / ".gemini" / "antigravity-cli" / "daemon" / "cli-server.json"
DEFAULT_STACK_MANIFEST = Path(r"E:\ViblivionQA\worktrees\pool\stack_manifest.json")

_CACHE: dict[str, Any] = {"ts": 0.0, "data": None}


def read_quota_snapshot(*, refresh: bool = False, max_age_s: float = 120.0) -> dict[str, Any]:
    """Return normalized 5-pool quota percentages and automatic multi-team circuit-breaker routing."""
    now = time.time()
    if not refresh and _CACHE["data"] is not None and (now - _CACHE["ts"]) < max_age_s:
        return dict(_CACHE["data"])

    payload: dict[str, Any] | None = None
    if refresh and DEFAULT_QUOTA_SCRIPT.is_file():
        try:
            res = subprocess.run(
                [sys.executable, "-I", str(DEFAULT_QUOTA_SCRIPT), "--refresh", "all", "--json"],
                capture_output=True,
                text=True,
                timeout=25,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if res.returncode == 0 and res.stdout.strip():
                payload = json.loads(res.stdout)
        except Exception:
            payload = None

    if payload is None:
        payload = _fallback_from_files()

    routing = (payload or {}).get("routing") or {}
    pools = routing.get("pools") or {}
    circuit = compute_team_circuit_breakers(pools)
    out = {
        "captured_at": now,
        "pools": pools,
        "routing": routing,
        "circuit_breakers": circuit,
    }
    _CACHE["ts"] = now
    _CACHE["data"] = out
    return out


def _fallback_from_files() -> dict[str, Any]:
    pools: dict[str, Any] = {}
    if not DEFAULT_QUOTA_DATA_DIR.is_dir():
        return {"routing": {"pools": pools}}
    try:
        codex = json.loads((DEFAULT_QUOTA_DATA_DIR / "codex_limits.json").read_text(encoding="utf-8"))
        w = (codex.get("windows") or {}).get("seven_day") or {}
        pools["codex_cli"] = {
            "available": bool(codex.get("allowed", True)),
            "state": "ok",
            "weekly_remaining_pct": w.get("remaining_pct"),
            "five_hour_remaining_pct": None,
        }
    except Exception:
        pass
    try:
        agy = json.loads((DEFAULT_QUOTA_DATA_DIR / "agy_quota.json").read_text(encoding="utf-8"))
        q = agy.get("quota") or {}
        pools["gemini"] = {
            "available": True,
            "state": "ok",
            "weekly_remaining_pct": round(
                float((q.get("gemini-weekly") or {}).get("remaining_fraction", 0)) * 100, 1
            ),
            "five_hour_remaining_pct": round(
                float((q.get("gemini-5h") or {}).get("remaining_fraction", 0)) * 100, 1
            ),
        }
        pools["agy_claude"] = {
            "available": True,
            "state": "ok",
            "weekly_remaining_pct": round(
                float((q.get("3p-weekly") or {}).get("remaining_fraction", 0)) * 100, 1
            ),
            "five_hour_remaining_pct": round(
                float((q.get("3p-5h") or {}).get("remaining_fraction", 0)) * 100, 1
            ),
        }
    except Exception:
        pass
    try:
        claude = json.loads((DEFAULT_QUOTA_DATA_DIR / "claude_limits.json").read_text(encoding="utf-8"))
        cw = claude.get("windows") or {}
        pools["claude_cli"] = {
            "available": claude.get("status") == "allowed",
            "state": "ok",
            "weekly_remaining_pct": (cw.get("seven_day") or {}).get("remaining_pct"),
            "five_hour_remaining_pct": (cw.get("five_hour") or {}).get("remaining_pct"),
        }
    except Exception:
        pass
    try:
        ds = json.loads((DEFAULT_QUOTA_DATA_DIR / "deepseek_limits.json").read_text(encoding="utf-8"))
        pools["deepseek_pi"] = {
            "available": bool(ds.get("is_available", True)),
            "state": "ok",
            "balance_usd": ds.get("balance_usd"),
        }
    except Exception:
        pass
    return {"routing": {"pools": pools}}


def compute_team_circuit_breakers(pools: dict[str, Any]) -> dict[str, Any]:
    """Compute live multi-team role routing & fallback decisions from the 5 quota buckets."""
    c_5h = _pct(pools, "claude_cli", "five_hour_remaining_pct", default=100.0)
    c_7d = _pct(pools, "claude_cli", "weekly_remaining_pct", default=100.0)
    x_7d = _pct(pools, "codex_cli", "weekly_remaining_pct", default=100.0)
    g_7d = _pct(pools, "gemini", "weekly_remaining_pct", default=100.0)
    g_5h = _pct(pools, "gemini", "five_hour_remaining_pct", default=100.0)
    p3_7d = _pct(pools, "agy_claude", "weekly_remaining_pct", default=100.0)

    claude_tight = (c_5h < 20.0) or (c_7d < 20.0)
    codex_tight = x_7d < 15.0
    gemini_tight = (g_7d < 25.0) or (g_5h < 15.0)

    notes: list[str] = []
    if claude_tight:
        watcher_backend = "agy-3p-sonnet-5.5" if p3_7d >= 15.0 else "codex-sol-6.2"
        notes.append(
            f"claude_cli < 20% ({c_5h:.0f}% 5h / {c_7d:.0f}% 7d): Watchers -> {watcher_backend}; QA -> Codex."
        )
    else:
        watcher_backend = "claude-sonnet (or agy-3p-sonnet-5.5)"

    if codex_tight:
        planner_backend = "deepseek-flash"
        notes.append(
            f"codex_cli < 15% ({x_7d:.0f}% 7d): planner -> deepseek-flash; pausing opportunistic mining."
        )
    else:
        planner_backend = "codex-cli:gpt-6.2-sol (low)"

    if gemini_tight:
        engine_exec = "Gemini Helium (High)"
        notes.append(
            f"gemini tight ({g_7d:.0f}% 7d): keeping Carbon High for root-cause only; edits/builds on Helium."
        )
    else:
        engine_exec = "Gemini Carbon (High) + Hydrogen/Helium"

    return {
        "claude_conserve": claude_tight,
        "codex_conserve": codex_tight,
        "gemini_conserve": gemini_tight,
        "active_assignments": {
            "engine_team": engine_exec,
            "pr_verifier": "AGY 3P Claude Opus 5.5" if p3_7d >= 10.0 else "Gemini Neon (High)",
            "session_watchers": watcher_backend,
            "qa_webui_builder": "Codex (Astra 6.3 / Sol 6.2)",
            "ux_and_behavior_lead": "AGY 3P Opus 5.5"
            if claude_tight and p3_7d >= 15.0
            else "Claude Opus 5.6",
            "rt_play_planner": planner_backend,
        },
        "notes": notes,
    }


def _pct(pools: dict[str, Any], key: str, field: str, *, default: float) -> float:
    val = (pools.get(key) or {}).get(field)
    return float(val) if isinstance(val, (int, float)) else default


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        process_query_limited = 0x1000
        still_active = 259
        handle = ctypes.windll.kernel32.OpenProcess(process_query_limited, False, int(pid))
        if not handle:
            return False
        try:
            code = ctypes.c_ulong(0)
            ok = ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
            return bool(ok) and int(code.value) == still_active
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
    try:
        os.kill(int(pid), 0)
        return True
    except OSError:
        return False


def _loopback_port_open(port: int, timeout_s: float = 0.15) -> bool:
    if port <= 0 or port > 65535:
        return False
    try:
        with socket.create_connection(("127.0.0.1", int(port)), timeout=timeout_s):
            return True
    except OSError:
        return False


_BRIDGE_LOCK = threading.Lock()
_BRIDGE_CACHE: dict[bool, tuple[Path, float, dict[str, Any]]] = {}


def read_bridge_and_stack_status(
    *,
    state_dir_override: Path | None = None,
    cli_server_json_override: Path | None = None,
    check_ports: bool = True,
) -> dict[str, Any]:
    """Read `multi-agent-bridge` service health, recent diagnostics, and fork PR stack manifest.

    Never returns PSK tokens (`antigravity-host.json`) or `csrfToken` (`cli-server.json`).
    """
    state_dir = state_dir_override or Path(
        os.environ.get("MULTI_AGENT_BRIDGE_STATE_DIR") or DEFAULT_BRIDGE_STATE_DIR
    )
    cli_srv_path = cli_server_json_override or DEFAULT_AGY_CLI_SERVER_JSON
    if state_dir_override is not None or cli_server_json_override is not None:
        return _bridge_status(state_dir, cli_srv_path, check_ports)
    with _BRIDGE_LOCK:
        hit = _BRIDGE_CACHE.get(check_ports)
        if hit is None or hit[0] != state_dir or time.monotonic() >= hit[1]:
            result = _bridge_status(state_dir, cli_srv_path, check_ports)
            hit = _BRIDGE_CACHE[check_ports] = state_dir, time.monotonic() + 5.0, result
        return hit[2].copy()


def _bridge_status(state_dir: Path, cli_srv_path: Path, check_ports: bool) -> dict[str, Any]:
    agy_plugin = Path.home() / ".gemini" / "config" / "plugins" / "multi-agent-bridge"
    claude_plugin = Path.home() / "plugins" / "multi-agent-bridge"

    host_live = False
    host_pid = 0
    host_port = 0
    host_file = state_dir / "antigravity-host.json"
    if host_file.is_file():
        try:
            raw_host = json.loads(host_file.read_text(encoding="utf-8"))
            candidates = [raw_host, *(raw_host.get("hosts") or [])]
            for cand in candidates:
                if not isinstance(cand, dict):
                    continue
                cpid = int(cand.get("pid") or 0)
                cport = int(cand.get("port") or 0)
                alive = _pid_alive(cpid) and (not check_ports or _loopback_port_open(cport))
                if alive:
                    host_live = True
                    host_pid = cpid
                    host_port = cport
                    break
        except Exception:
            pass

    agy_srv_live = False
    agy_srv_pid = 0
    agy_srv_port = 0
    agy_srv_ver = ""
    if cli_srv_path.is_file():
        try:
            raw_srv = json.loads(cli_srv_path.read_text(encoding="utf-8"))
            spid = int(raw_srv.get("pid") or 0)
            sport = int(raw_srv.get("port") or 0)
            agy_srv_ver = str(raw_srv.get("version") or "")
            if _pid_alive(spid) and (not check_ports or _loopback_port_open(sport)):
                agy_srv_live = True
                agy_srv_pid = spid
                agy_srv_port = sport
        except Exception:
            pass

    recent_diag: list[dict[str, Any]] = []
    diag_dir = state_dir / "diagnostics"
    if diag_dir.is_dir():
        files = sorted(diag_dir.glob("bridge-*.jsonl"), reverse=True)[:2]
        for f in files:
            try:
                with f.open("rb") as stream:
                    offset = max(0, stream.seek(0, os.SEEK_END) - 32768)
                    stream.seek(offset)
                    tail = stream.read(32768)
                if offset:
                    tail = tail.partition(b"\n")[2]
                for line in reversed(tail.decode("utf-8", errors="replace").splitlines()[-25:]):
                    if line.strip():
                        recent_diag.append(json.loads(line))
                        if len(recent_diag) >= 15:
                            break
            except Exception:
                pass
            if len(recent_diag) >= 15:
                break

    stack_manifest: dict[str, Any] = {}
    if DEFAULT_STACK_MANIFEST.is_file():
        try:
            stack_manifest = json.loads(DEFAULT_STACK_MANIFEST.read_text(encoding="utf-8"))
        except Exception:
            stack_manifest = {}

    return {
        "bridge": {
            "service_task": "viblivion-qa-bridge",
            "plugin_installed": claude_plugin.is_dir(),
            "antigravity_staged": (agy_plugin / "scripts" / "antigravity-host.mjs").is_file(),
            "host_live": host_live,
            "host_pid": host_pid,
            "host_port": host_port,
            "agy_server_live": agy_srv_live,
            "agy_server_pid": agy_srv_pid,
            "agy_server_port": agy_srv_port,
            "agy_server_version": agy_srv_ver,
            "state_dir": str(state_dir),
            "state_dir_exists": state_dir.is_dir(),
            "recent_events": recent_diag,
        },
        "stacks": stack_manifest,
    }
