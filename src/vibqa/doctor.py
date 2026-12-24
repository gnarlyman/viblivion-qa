"""Preflight environment and dependency checks (vibqa doctor)."""

from __future__ import annotations

import ctypes
import json
import os
import shutil
import socket
import struct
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


def _has_steamstub_bind_section(exe_path: Path) -> bool:
    """Detect SteamStub DRM (.bind PE section) on Retail Oblivion.exe."""
    try:
        with exe_path.open("rb") as fh:
            head = fh.read(4096)
        if len(head) < 0x100 or head[:2] != b"MZ":
            return False
        pe_off = struct.unpack_from("<I", head, 0x3C)[0]
        if pe_off + 24 >= len(head) or head[pe_off : pe_off + 4] != b"PE\x00\x00":
            return False
        num_sections = struct.unpack_from("<H", head, pe_off + 6)[0]
        opt_size = struct.unpack_from("<H", head, pe_off + 20)[0]
        sec_off = pe_off + 24 + opt_size
        for i in range(num_sections):
            off = sec_off + i * 40
            if off + 8 > len(head):
                break
            sec_name = head[off : off + 8].rstrip(b"\x00").decode("ascii", errors="ignore").lower()
            if sec_name == ".bind":
                return True
    except OSError:
        return False
    return False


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


def _loose_data_problems(data: Path) -> list[str]:
    """Check GOTY loose assets omitted from the top-level archive manifest (H-511)."""
    problems = [f"{name}/ missing" for name in ("Music", "Video", "LSData") if not (data / name).is_dir()]
    # Package 13 is used by the QA HDR profile. Match ShaderBuffer::Load's
    # header and payload length checks without reading the entire file.
    package = data / "Shaders" / "shaderpackage013.sdp"
    try:
        with package.open("rb") as stream:
            header = stream.read(12)
            size = os.fstat(stream.fileno()).st_size
    except OSError:
        problems.append("Shaders/shaderpackage013.sdp missing or unreadable")
    else:
        if len(header) != 12:
            problems.append("Shaders/shaderpackage013.sdp truncated header")
        else:
            version, count, payload = struct.unpack("<III", header)
            if version != 100 or not count or payload < 260 * count or size < 12 + payload:
                problems.append("Shaders/shaderpackage013.sdp invalid header or truncated payload")
    return problems


def _mods_state(cfg: AppConfig) -> tuple[str, str]:
    """(problem, summary) of the mods in scenarios/mods.json. Reads only, without checking every file."""
    from vibqa.mods import store
    from vibqa.mods.pins import PinError, load_pins
    from vibqa.mods.unpack import find_7zip

    try:
        pins, root = load_pins(cfg.scenarios_dir), store.store_root(cfg)
        if not pins:
            return "", "No mods pinned"
        store.check_store_root(cfg, root)
        absent = [name for name, pin in pins.items() if store.find_package(root, pin) is None]
    except (PinError, store.ModsInvalid, OSError) as exc:
        return str(exc), ""
    if absent and find_7zip() is None:
        return f"7-Zip is needed to unpack: {', '.join(absent)}", ""
    return (f"Not unpacked: {', '.join(absent)}" if absent else ""), f"{len(pins)} ready in {root}"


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
                "fix_hint": "" if status == "ok" else fix_hint,
            }
        )

    # 1. Python venv
    add(
        "python_venv",
        "ok",
        f"Python {sys.version.split()[0]} ({sys.executable})",
        detail={"executable": sys.executable, "prefix": sys.prefix},
    )

    # 2. Disk space (>= 20 GB hard requirement, >= 40 GB recommended for full sweeps)
    disk_details: dict[str, float] = {}
    min_free = 999999.0
    disk_error = False
    for label, p in (("repo_drive", cfg.repo_root), ("artifacts_drive", cfg.artifacts_root)):
        probe = p if p.exists() else Path(p.anchor or p.parent)
        try:
            usage = shutil.disk_usage(probe)
            free_gb = round(usage.free / (1024**3), 1)
            disk_details[label] = free_gb
            min_free = min(min_free, free_gb)
        except OSError:
            disk_details[label] = -1.0
            disk_error = True
    disk_status = "fail" if (disk_error or min_free < 20.0) else ("warn" if min_free < 40.0 else "ok")
    add(
        "disk_space",
        disk_status,
        f"Free: repo {disk_details.get('repo_drive')} GB, artifacts {disk_details.get('artifacts_drive')} GB",
        required=(disk_status == "fail"),
        detail=disk_details,
        fix_hint="Keep >= 20 GB free (>= 40 GB recommended for full 66-scenario sweeps).",
    )

    # 3. Interactive Windows session check (Session 0 blocks Vulkan/D3D9 windows)
    sid = _check_session_id()
    if sid is None:
        add(
            "interactive_session",
            "warn",
            "Non-Windows OS detected (game runners require Windows; offline diff/audit tools work)",
            required=False,
        )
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

    # 4. Pinned sandbox config & Game Data manifest
    cfg_problems = verify_sandbox_config(cfg.sandbox_config_dir, game_dir=None, check_data=False)
    add(
        "sandbox_config_hashes",
        "ok" if not cfg_problems else "fail",
        "All pinned sandbox files match SHA-256 manifest" if not cfg_problems else "; ".join(cfg_problems),
        detail={"problems": cfg_problems},
        fix_hint="Restore unmodified files in sandbox_config/ from git.",
    )

    game_data_exists = (cfg.game_dir / "Data" / "Oblivion.esm").is_file()
    if not game_data_exists:
        add(
            "game_data_manifest",
            "warn",
            f"Oblivion Data folder not found at {cfg.game_dir / 'Data'}",
            required=False,
            detail={"game_dir": str(cfg.game_dir)},
            fix_hint="Set `game_dir` in config.toml to your 2006 Oblivion GOTY Deluxe installation.",
        )
    else:
        data_problems = verify_sandbox_config(cfg.sandbox_config_dir, game_dir=cfg.game_dir, check_data=True)
        data_only = [p for p in data_problems if p not in cfg_problems]
        add(
            "game_data_manifest",
            "ok" if not data_only else "warn",
            "Oblivion GOTY Deluxe Data archives verified"
            if not data_only
            else f"{len(data_only)} Data archive difference(s) (missing DLC or modified files)",
            required=False,
            detail={"problems": data_only[:10], "game_dir": str(cfg.game_dir)},
            fix_hint="Use an unmodified Oblivion GOTY Deluxe Data directory for exact Retail parity.",
        )
        loose = _loose_data_problems(cfg.game_dir / "Data")
        add(
            "game_data_loose",
            "fail" if loose else "ok",
            ", ".join(loose) if loose else "Shader package 13 and Music, Video, LSData directories present",
            detail={"problems": loose, "game_dir": str(cfg.game_dir)},
            fix_hint="Check game_dir and verify the installation with the game launcher before capturing.",
        )

    # 5. Retail 32-bit exe & stand-ins
    if not cfg.retail_exe.is_file():
        add(
            "retail_exe",
            "warn",
            f"{cfg.retail_exe} (missing)",
            required=False,
            fix_hint="Set `retail_exe` in config.toml to your 32-bit Oblivion 1.2.0416 executable.",
        )
    elif _has_steamstub_bind_section(cfg.retail_exe):
        add(
            "retail_exe",
            "warn",
            f"{cfg.retail_exe} (SteamStub .bind detected)",
            required=False,
            fix_hint=(
                "Steam's encrypted Oblivion.exe may exit early in isolated sandboxes; "
                "use GOG Oblivion.exe or unpack a copy with Steamless and point `retail_exe` to it."
            ),
        )
    else:
        add("retail_exe", "ok", f"{cfg.retail_exe} (ready)", required=False)

    missing_std = [d for d in REQUIRED_STANDINS if not (cfg.standins_dir / d).is_file()]
    add(
        "retail_standins",
        "ok" if not missing_std else "warn",
        f"Stand-ins ready in {cfg.standins_dir}" if not missing_std else f"Missing: {', '.join(missing_std)}",
        required=False,
        fix_hint="Run `uv run vibqa build-standins` (or `uv run vibqa init`) with VS 2022+ Build Tools.",
    )

    # 6. Optional Tier-2 SDL2 proxy shim DLL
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
        fix_hint="Run `uv run vibqa build-shim` (or `uv run vibqa init`) to build the Tier-2 SDL2 shim.",
    )

    # 6b. Pinned mods that scenarios use
    mods_problem, mods_summary = _mods_state(cfg)
    add(
        "scenario_mods",
        "warn" if mods_problem else "ok",
        mods_problem or mods_summary,
        required=False,
        fix_hint="Open Settings, Mods for scenarios. Scenarios without their mods fail, all others run.",
    )

    # 7. Vulkan runtime
    vk_dll = Path(os.environ.get("WINDIR", r"C:\Windows")) / "System32" / "vulkan-1.dll"
    add(
        "vulkan_runtime",
        "ok" if vk_dll.is_file() else ("warn" if os.name != "nt" else "fail"),
        f"{vk_dll} {'present' if vk_dll.is_file() else 'missing'}",
        required=(os.name == "nt"),
        fix_hint="Install up-to-date GPU drivers with Vulkan 1.2+ support.",
    )

    # 8. Visual Studio C++ Build Tools
    vs = detect_vs2022()
    if vs.get("found"):
        vs_name = vs.get("displayName", "Visual Studio")
        add(
            "vs2022_toolchain",
            "ok",
            f"{vs_name} {vs.get('installationVersion')} (VC {vs.get('vcToolsVersion')})",
            required=False,
            detail=vs,
        )
    else:
        add(
            "vs2022_toolchain",
            "warn",
            vs.get("reason", "Visual Studio Build Tools not found"),
            required=False,
            detail=vs,
            fix_hint=(
                "Install Visual Studio 2022+ Build Tools ('Desktop development with C++') "
                "to build DLL shims or viblivion git refs."
            ),
        )

    # 9. Optional local viblivion source checkout (only needed for git-ref builds & C++ static audits)
    git_info = _check_git_repo(cfg.viblivion_repo)
    if not git_info.get("exists"):
        add(
            "viblivion_repo",
            "warn",
            f"Not cloned at {cfg.viblivion_repo} (optional — release builds work without source)",
            required=False,
            fix_hint=(
                "Clone https://github.com/new-coke/viblivion and set `viblivion_repo` "
                "in config.toml if building git refs locally."
            ),
        )
    else:
        clean_lbl = "clean" if git_info["clean"] else "uncommitted changes"
        add(
            "viblivion_repo",
            "ok" if git_info["clean"] else "warn",
            f"{git_info['branch']}@{git_info['head']} ({clean_lbl})",
            required=False,
            detail=git_info,
            fix_hint="Clean working tree recommended before building local branches.",
        )

        # Only check source-build deps when a local viblivion source checkout is present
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
        add(
            "shaderc_dll",
            "ok" if found_shaderc else "warn",
            found_shaderc
            or "shaderc_shared.dll / VULKAN_SDK not found (only needed when compiling viblivion from source)",
            required=False,
            fix_hint="Install LunarG Vulkan SDK (1.3+) if building viblivion from C++ source.",
        )

        deps_dir = cfg.viblivion_repo / "toolchain" / "deps"
        ffmpeg_dir = cfg.viblivion_repo / "toolchain" / "ffmpeg"
        deps_ok = (
            any(deps_dir.glob("SDL2-*")) and any(deps_dir.glob("openal-soft-*"))
            if deps_dir.is_dir()
            else False
        )
        ffmpeg_ok = (ffmpeg_dir / "include").is_dir() and (ffmpeg_dir / "bin").is_dir()
        if deps_ok and ffmpeg_ok:
            add(
                "viblivion_deps",
                "ok",
                "SDL2, OpenAL Soft, and FFmpeg build dependencies present",
                required=False,
            )
        else:
            missing = []
            if not deps_ok:
                missing.append("toolchain/deps")
            if not ffmpeg_ok:
                missing.append("toolchain/ffmpeg")
            add(
                "viblivion_deps",
                "warn",
                f"Missing {', '.join(missing)} (only needed when compiling viblivion from source)",
                required=False,
                fix_hint=(
                    "Run `python -I toolchain/tools/get_deps.py` and `build_ffmpeg.py` "
                    "inside viblivion."
                ),
            )

    # 10. Web service port
    listening = _port_listening(cfg.web_port)
    add(
        f"service_port_{cfg.web_port}",
        "ok" if listening else "warn",
        f"Port {cfg.web_port} is {'listening' if listening else 'idle (WebUI server not running)'}",
        required=False,
        fix_hint="Run `uv run vibqa serve` to start the WebUI and worker.",
    )

    overall_ok = all(c["status"] != "fail" for c in checks)
    return {"ok": overall_ok, "checks": checks}
