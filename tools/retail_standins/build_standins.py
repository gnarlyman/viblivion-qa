"""Reproducible 32-bit (x86) MSVC build script for Retail Oblivion stand-in DLLs.

Compiles d3d9.dll, dinput8.dll, dsound.dll, and binkw32.dll using Visual Studio
2022+ Build Tools (vcvarsall.bat x86) into tools/retail_standins/out/.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

STANDIN_TARGETS: tuple[tuple[str, str], ...] = (
    ("d3d9", ""),
    ("dinput8", ""),
    ("dsound", ""),
    ("binkw32", "/EXPORT:StandinRunWorkers=_StandinRunWorkers@0"),
)

VSWHERE_DEFAULT = Path(r"C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe")
VCVARSALL_FALLBACKS = (
    Path(r"C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvarsall.bat"),
    Path(r"C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvarsall.bat"),
    Path(r"C:\Program Files\Microsoft Visual Studio\2022\Professional\VC\Auxiliary\Build\vcvarsall.bat"),
    Path(r"C:\Program Files\Microsoft Visual Studio\2022\Enterprise\VC\Auxiliary\Build\vcvarsall.bat"),
)


def find_vcvarsall() -> Path:
    """Locate vcvarsall.bat via vswhere.exe or standard Visual Studio install roots."""
    vswhere = Path(shutil.which("vswhere") or VSWHERE_DEFAULT)
    if vswhere.is_file():
        res = subprocess.run(
            [str(vswhere), "-latest", "-products", "*", "-format", "json"],
            capture_output=True,
            text=True,
        )
        if res.returncode == 0 and res.stdout.strip():
            items = json.loads(res.stdout)
            if items:
                inst = Path(items[0].get("installationPath", ""))
                cand = inst / "VC" / "Auxiliary" / "Build" / "vcvarsall.bat"
                if cand.is_file():
                    return cand
    for cand in VCVARSALL_FALLBACKS:
        if cand.is_file():
            return cand
    raise FileNotFoundError(
        "Could not find Visual Studio vcvarsall.bat. Install Visual Studio 2022+ Build Tools "
        "with the 'Desktop development with C++' workload."
    )


def build_standins(out_dir: Path | None = None, *, quiet: bool = False) -> list[Path]:
    """Compile all four 32-bit Retail stand-in DLLs and return their output paths."""
    src_dir = Path(__file__).resolve().parent
    target_dir = Path(out_dir) if out_dir is not None else (src_dir / "out")
    obj_dir = target_dir / "obj"
    target_dir.mkdir(parents=True, exist_ok=True)
    obj_dir.mkdir(parents=True, exist_ok=True)

    vcvarsall = find_vcvarsall()
    lines = ["@echo off", f'call "{vcvarsall}" x86 >nul || exit /b 1']
    built_paths: list[Path] = []
    for name, extra_link in STANDIN_TARGETS:
        src_cpp = src_dir / f"{name}.cpp"
        out_obj = obj_dir / f"{name}.obj"
        out_dll = target_dir / f"{name}.dll"
        if out_dll.is_file():
            out_dll.unlink()
        built_paths.append(out_dll)
        # /Brepro: byte-reproducible output. The Retail golden fingerprint hashes these DLLs (H-33),
        # so a rebuild of unchanged source must not make every golden stale (H-40).
        lines.append(
            f'cl.exe /nologo /Brepro /O2 /EHsc /MT /W0 /LD /I"{src_dir}" "{src_cpp}" '
            f'/Fo:"{out_obj}" /Fe:"{out_dll}" '
            f"/link /NOLOGO /Brepro {extra_link} kernel32.lib user32.lib || exit /b 1"
        )

    cmd_path = obj_dir / "_build_standins.cmd"
    cmd_path.write_text("\r\n".join(lines) + "\r\n", encoding="ascii")
    try:
        res = subprocess.run(
            ["cmd.exe", "/c", str(cmd_path)],
            cwd=str(target_dir),
            capture_output=True,
            text=True,
        )
    finally:
        cmd_path.unlink(missing_ok=True)
    if res.returncode != 0:
        msg = (res.stderr or res.stdout or f"exit code {res.returncode}").strip()
        raise RuntimeError(f"Stand-in DLL build failed: {msg}")

    missing = [p.name for p in built_paths if not p.is_file()]
    if missing:
        raise RuntimeError(f"Stand-in DLL build did not produce: {', '.join(missing)}")

    if not quiet:
        for p in built_paths:
            print(f"Built {p} ({p.stat().st_size:,} bytes)")
    built_paths.append(build_obse_launcher(target_dir, quiet=quiet))
    return built_paths


def build_obse_launcher(out_dir: Path | None = None, *, quiet: bool = False) -> Path:
    """Compile 32-bit retail_obse_launch.exe without touching the 4 stand-in DLLs."""
    src_dir = Path(__file__).resolve().parent
    target_dir = Path(out_dir) if out_dir is not None else (src_dir / "out")
    obj_dir = target_dir / "obj"
    target_dir.mkdir(parents=True, exist_ok=True)
    obj_dir.mkdir(parents=True, exist_ok=True)

    vcvarsall = find_vcvarsall()
    src_cpp = src_dir / "retail_obse_launch.cpp"
    out_obj = obj_dir / "retail_obse_launch.obj"
    out_exe = target_dir / "retail_obse_launch.exe"
    if out_exe.is_file():
        out_exe.unlink()
    lines = [
        "@echo off",
        f'call "{vcvarsall}" x86 >nul || exit /b 1',
        f'cl.exe /nologo /Brepro /O2 /EHsc /MT /W0 "{src_cpp}" '
        f'/Fo:"{out_obj}" /Fe:"{out_exe}" '
        f"/link /NOLOGO /Brepro /SUBSYSTEM:CONSOLE kernel32.lib || exit /b 1",
    ]
    cmd_path = obj_dir / "_build_obse_launcher.cmd"
    cmd_path.write_text("\r\n".join(lines) + "\r\n", encoding="ascii")
    try:
        res = subprocess.run(
            ["cmd.exe", "/c", str(cmd_path)],
            cwd=str(target_dir),
            capture_output=True,
            text=True,
        )
    finally:
        cmd_path.unlink(missing_ok=True)
    if res.returncode != 0 or not out_exe.is_file():
        msg = (res.stderr or res.stdout or f"exit code {res.returncode}").strip()
        raise RuntimeError(f"retail_obse_launch.exe build failed: {msg}")
    if not quiet:
        print(f"Built {out_exe} ({out_exe.stat().st_size:,} bytes)")
    return out_exe


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build 32-bit Retail Oblivion stand-in DLLs")
    parser.add_argument("--out-dir", type=Path, default=None, help="Output directory for *.dll")
    parser.add_argument(
        "--launcher-only",
        action="store_true",
        help="Build only retail_obse_launch.exe without rebuilding the 4 stand-in DLLs",
    )
    parser.add_argument("--quiet", action="store_true", help="Suppress per-DLL progress lines")
    args = parser.parse_args(argv)
    try:
        if args.launcher_only:
            build_obse_launcher(args.out_dir, quiet=args.quiet)
        else:
            build_standins(args.out_dir, quiet=args.quiet)
    except (FileNotFoundError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
