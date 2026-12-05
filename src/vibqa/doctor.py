"""Preflight environment and dependency checks (vibqa doctor)."""

from __future__ import annotations

import ctypes
import json
import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path
from typing import Any

from vibqa.config import AppConfig
from vibqa.sandbox import verify_sandbox_config

VSWHERE_DEFAULT = Path(r"C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe")
REQUIRED_STANDINS = ("d3d9.dll", "dinput8.dll", "binkw32.dll", "dsound.dll")


def detect_vs2022() -> dict[str, Any]:
    """Query vswhere.exe for VS2022+ BuildTools/Community installation and VCTools version."""
    vswhere = Path(shutil.which("vswhere") or VSWHERE_DEFAULT)
    if not vswhere.is_file():
        return {"found": False, "reason": f"vswhere.exe not found at {vswhere}"}
    res = subprocess.run(
        [str(vswhere), "-latest", "-products", "*", "-format", "json"],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0 or not res.stdout.strip():
        return {"found": False, "reason": res.stderr.strip() or "vswhere returned empty output"}
    items = json.loads(res.stdout)
    if not items:
        return {"found": False, "reason": "No Visual Studio installation found"}
    info = items[0]
    inst_path = Path(info.get("installationPath", ""))
    inst_ver = str(info.get("installationVersion", ""))
    vc_tools_file = inst_path / "VC" / "Auxiliary" / "Build" / "Microsoft.VCToolsVersion.default.txt"
    vc_tools_ver = vc_tools_file.read_text(encoding="utf-8").strip() if vc_tools_file.is_file() else ""
    vcvars = inst_path / "VC" / "Auxiliary" / "Build" / "vcvarsall.bat"
    return {
        "found": vcvars.is_file(),
        "installationPath": str(inst_path),
        "installationVersion": inst_ver,
        "vcToolsVersion": vc_tools_ver,
        "vcvarsall": str(vcvars),
        "displayName": info.get("displayName", ""),
    }


def _check_session_id() -> int | None:
    if os.name != "nt":
        return None
    try:
        sid = ctypes.c_uint32(0)
        pid = ctypes.windll.kernel32.GetCurrentProcessId()
        ok = ctypes.windll.kernel32.ProcessIdToSessionId(pid, ctypes.byref(sid))
        return int(sid.value) if ok else None
    except Exception:
        return None


def _port_listening(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.25)
        return s.connect_ex(("127.0.0.1", port)) == 0


def _check_git_repo(repo: Path) -> dict[str, Any]:
    if not (repo / ".git").exists():
        return {"exists": False}
    rem = subprocess.run(["git", "-C", str(repo), "remote", "-v"], capture_output=True, text=True)
    st = subprocess.run(["git", "-C", str(repo), "status", "--porcelain"], capture_output=True, text=True)
    head = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--short", "HEAD"], capture_output=True, text=True
    )
    branch = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--abbrev-ref", "HEAD"], capture_output=True, text=True
    )
    return {
        "exists": True,
        "clean": len(st.stdout.strip()) == 0,
        "head": head.stdout.strip(),
        "branch": branch.stdout.strip(),
        "remotes": rem.stdout.strip().splitlines(),
    }


def run_doctor(cfg: AppConfig) -> dict[str, Any]:
    """Run all non-destructive environment, dependency, and toolchain preflight checks."""
    checks: list[dict[str, Any]] = []

    def add(
        name: str,
        status: str,
        summary: str,
        *,
        required: bool = True,
        detail: Any = None,
        fix_hint: str = "",
    ) -> None:
        checks.append(
            {
                "name": name,
                "status": status,  # ok | warn | fail
                "required": required,
                "summary": summary,
                "detail": detail,
                "fix_hint": fix_hint,
            }
        )

    # 1. Python venv
    add(
        "python_venv",
        "ok",
        f"Python {sys.version.split()[0]} ({sys.executable})",
        detail={"executable": sys.executable, "prefix": sys.prefix},
    )

    # 2. Disk space (>= 40 GB)
    disk_details: dict[str, float] = {}
    disk_ok = True
    for label, p in (("repo_drive", cfg.repo_root), ("artifacts_drive", cfg.artifacts_root)):
        probe = p if p.exists() else p.anchor or p.parent
        try:
            usage = shutil.disk_usage(probe)
            free_gb = round(usage.free / (1024**3), 1)
            disk_details[label] = free_gb
            if free_gb < 40.0:
                disk_ok = False
        except OSError:
            disk_details[label] = -1.0
            disk_ok = False
    add(
        "disk_space",
        "ok" if disk_ok else "fail",
        f"Free: repo {disk_details.get('repo_drive')} GB, artifacts {disk_details.get('artifacts_drive')} GB",
        detail=disk_details,
        fix_hint="Free at least 40 GB on both repo and artifacts drives.",
    )

    # 3. Interactive Windows session check (Session 0 blocks Vulkan/D3D9 windows)
    sid = _check_session_id()
    if sid is None:
        add("interactive_session", "warn", "Non-Windows or session unknown", required=False)
    elif sid == 0:
        add(
            "interactive_session",
            "fail",
            "Running in Session 0 (headless service session); GPU/D3D9/Vulkan windows cannot render!",
            detail={"session_id": sid},
            fix_hint="Run from an interactive user desktop or install service with -LogonType Interactive.",
        )
    else:
        add("interactive_session", "ok", f"Interactive Windows session #{sid}", detail={"session_id": sid})

    # 4. viblivion repo
    git_info = _check_git_repo(cfg.viblivion_repo)
    if not git_info.get("exists"):
        add("viblivion_repo", "fail", f"Missing git repo at {cfg.viblivion_repo}")
    else:
        clean_lbl = "clean" if git_info["clean"] else "dirty"
        hint = "" if git_info["clean"] else "Keep viblivion worktree clean so PR branches stay spotless."
        add(
            "viblivion_repo",
            "ok" if git_info["clean"] else "warn",
            f"{git_info['branch']}@{git_info['head']} ({clean_lbl})",
            detail=git_info,
            fix_hint=hint,
        )

    # 5. VS2022 toolchain via vswhere
    vs = detect_vs2022()
    if vs.get("found"):
        vs_name = vs.get("displayName", "VS2022")
        add(
            "vs2022_toolchain",
            "ok",
            f"{vs_name} {vs.get('installationVersion')} (VC {vs.get('vcToolsVersion')})",
            detail=vs,
        )
    else:
        add(
            "vs2022_toolchain",
            "warn",
            vs.get("reason", "VS2022 not found"),
            required=False,
            detail=vs,
            fix_hint="Install Visual Studio 2022 Build Tools with Desktop C++ workload.",
        )

    # 6. Vulkan runtime & shaderc_shared.dll
    vk_dll = Path(r"C:\Windows\System32\vulkan-1.dll")
    add(
        "vulkan_runtime",
        "ok" if vk_dll.is_file() else "fail",
        f"{vk_dll} {'present' if vk_dll.is_file() else 'missing'}",
    )

    shaderc_candidates = [
        cfg.viblivion_repo / "build" / "x64" / "viblivion" / "shaderc_shared.dll",
        cfg.viblivion_repo / "build" / "x64" / "shaderc_shared.dll",
    ]
    vk_sdk = os.environ.get("VULKAN_SDK", "")
    if vk_sdk:
        shaderc_candidates.append(Path(vk_sdk) / "Bin" / "shaderc_shared.dll")
    found_shaderc = next((str(p) for p in shaderc_candidates if p.is_file()), "")
    if not found_shaderc:
        found_shaderc = shutil.which("shaderc_shared.dll") or ""
    shaderc_msg = (
        found_shaderc
        or "shaderc_shared.dll / VULKAN_SDK not configured (needed for Phase 1 viblivion build)"
    )
    add(
        "shaderc_dll",
        "ok" if found_shaderc else "warn",
        shaderc_msg,
        required=False,
        fix_hint="Install Vulkan SDK (1.3+) or place shaderc_shared.dll in PATH / runtime folder.",
    )

    # 7. viblivion deps & ffmpeg
    deps_dir = cfg.viblivion_repo / "toolchain" / "deps"
    ffmpeg_dir = cfg.viblivion_repo / "toolchain" / "ffmpeg"
    deps_ok = (deps_dir / "SDL2-2.30.12").is_dir() and (deps_dir / "openal-soft-1.25.2-bin").is_dir()
    ffmpeg_ok = (ffmpeg_dir / "include").is_dir() and (ffmpeg_dir / "bin").is_dir()
    if deps_ok and ffmpeg_ok:
        add("viblivion_deps", "ok", "SDL2, OpenAL Soft, minimp3, and FFmpeg present")
    else:
        missing = []
        if not deps_ok:
            missing.append("toolchain/deps")
        if not ffmpeg_ok:
            missing.append("toolchain/ffmpeg")
        add(
            "viblivion_deps",
            "warn",
            f"Not set up yet: {', '.join(missing)} (needed for Phase 1 viblivion builds)",
            required=False,
            fix_hint="Run `python -I toolchain/tools/get_deps.py` and `build_ffmpeg.py` inside viblivion.",
        )

    # 8. Pinned sandbox config & Game Data manifest
    cfg_problems = verify_sandbox_config(cfg.sandbox_config_dir, game_dir=None, check_data=False)
    add(
        "sandbox_config_hashes",
        "ok" if not cfg_problems else "fail",
        "All pinned sandbox files match SHA-256 manifest" if not cfg_problems else "; ".join(cfg_problems),
        detail={"problems": cfg_problems},
    )

    data_problems = verify_sandbox_config(cfg.sandbox_config_dir, game_dir=cfg.game_dir, check_data=True)
    # Filter to Data-only problems
    data_only = [p for p in data_problems if p not in cfg_problems]
    add(
        "game_data_manifest",
        "ok" if not data_only else "warn",
        "Game Data archives match pinned size/mtime" if not data_only else f"{len(data_only)} differences",
        required=False,
        detail={"problems": data_only[:10], "game_dir": str(cfg.game_dir)},
    )

    # 9. Retail 32-bit exe & stand-ins
    retail_ok = cfg.retail_exe.is_file()
    add(
        "retail_exe",
        "ok" if retail_ok else "warn",
        f"{cfg.retail_exe} ({'found' if retail_ok else 'missing'})",
        required=False,
    )

    missing_std = [d for d in REQUIRED_STANDINS if not (cfg.standins_dir / d).is_file()]
    add(
        "retail_standins",
        "ok" if not missing_std else "warn",
        f"Stand-ins ready in {cfg.standins_dir}" if not missing_std else f"Missing: {', '.join(missing_std)}",
        required=False,
    )

    # 10. Optional Tier-2 SDL2 proxy shim DLL
    shim_ok = cfg.shim_dll.is_file()
    shim_summary = (
        f"{cfg.shim_dll} ({cfg.shim_dll.stat().st_size:,} bytes)"
        if shim_ok
        else f"Not built ({cfg.shim_dll})"
    )
    add(
        "sdl2_proxy_shim",
        "ok" if shim_ok else "warn",
        shim_summary,
        required=False,
        detail={"path": str(cfg.shim_dll), "exists": shim_ok},
        fix_hint="Run python tools/vib_shim/build_shim.py to build optional Tier-2 SDL2 proxy shim.",
    )

    # 11. Web service port
    listening = _port_listening(cfg.web_port)
    add(
        f"service_port_{cfg.web_port}",
        "ok" if listening else "warn",
        f"Port {cfg.web_port} is {'listening' if listening else 'idle (service not started yet)'}",
        required=False,
    )

    overall_ok = all(c["status"] != "fail" for c in checks)
    return {"ok": overall_ok, "checks": checks}
