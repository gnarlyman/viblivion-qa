"""Pure-Python PE32/PE64 import and delay-load DLL dependency auditor."""

from __future__ import annotations

import struct
from pathlib import Path
from typing import Any

IMAGE_FILE_MACHINE_I386 = 0x014C
IMAGE_FILE_MACHINE_AMD64 = 0x8664

FORBIDDEN_VIBLIVION_IMPORTS = {
    "d3d9.dll",
    "dinput8.dll",
    "dsound.dll",
    "binkw32.dll",
    "vcruntime140d.dll",
    "vcruntime140_1d.dll",
    "msvcp140d.dll",
    "ucrtbased.dll",
}

FORBIDDEN_PREFIXES = ("d3dx9_", "d3dcompiler_")


def _rva_to_offset(sections: list[tuple[int, int, int, int]], rva: int) -> int | None:
    for va, vs, rp, rs in sections:
        span = max(vs, rs)
        if va <= rva < va + span:
            return rp + (rva - va)
    return None


def _read_cstr(data: bytes, offset: int | None) -> str:
    if offset is None or offset < 0 or offset >= len(data):
        return ""
    end = data.find(b"\x00", offset)
    if end == -1:
        end = len(data)
    return data[offset:end].decode("ascii", errors="replace")


def parse_pe_imports(exe_path: Path) -> dict[str, Any]:
    """Parse PE32/PE64 headers to extract machine architecture, direct imports, and delay-load imports."""
    data = exe_path.read_bytes()
    if len(data) < 0x100 or data[:2] != b"MZ":
        raise ValueError(f"Not a valid MZ/PE binary: {exe_path}")
    pe_off = struct.unpack_from("<I", data, 0x3C)[0]
    if data[pe_off : pe_off + 4] != b"PE\x00\x00":
        raise ValueError(f"Missing PE signature: {exe_path}")

    machine, num_sections, _, _, _, opt_size, _ = struct.unpack_from("<HHIIIHH", data, pe_off + 4)
    opt_off = pe_off + 24
    magic = struct.unpack_from("<H", data, opt_off)[0]
    if magic == 0x20B:  # PE32+
        dd_off = opt_off + 112
        arch = "x64" if machine == IMAGE_FILE_MACHINE_AMD64 else f"0x{machine:04X}"
    elif magic == 0x10B:  # PE32
        dd_off = opt_off + 96
        arch = "x86" if machine == IMAGE_FILE_MACHINE_I386 else f"0x{machine:04X}"
    else:
        raise ValueError(f"Unknown PE optional header magic 0x{magic:04X}: {exe_path}")

    sec_off = opt_off + opt_size
    sections: list[tuple[int, int, int, int]] = []
    for i in range(num_sections):
        _, vs, va, rs, rp = struct.unpack_from("<8sIIII", data, sec_off + i * 40)
        sections.append((va, vs, rp, rs))

    imp_rva, imp_size = struct.unpack_from("<II", data, dd_off + 8 * 1)
    delay_rva, delay_size = struct.unpack_from("<II", data, dd_off + 8 * 13)

    direct_imports: list[str] = []
    if imp_rva and imp_size:
        off = _rva_to_offset(sections, imp_rva)
        while off is not None and off + 20 <= len(data):
            oft, _, _, name_rva, ft = struct.unpack_from("<IIIII", data, off)
            if oft == 0 and name_rva == 0 and ft == 0:
                break
            dll_name = _read_cstr(data, _rva_to_offset(sections, name_rva))
            if dll_name:
                direct_imports.append(dll_name)
            off += 20

    delay_imports: list[str] = []
    if delay_rva and delay_size:
        off = _rva_to_offset(sections, delay_rva)
        while off is not None and off + 32 <= len(data):
            attrs, name_rva, _, _, _, _, _, _ = struct.unpack_from("<IIIIIIII", data, off)
            if attrs == 0 and name_rva == 0:
                break
            # Attributes bit 0 == 1 means RVA; 0 means legacy VA (not used in PE32+ x64)
            if attrs & 1:
                dll_name = _read_cstr(data, _rva_to_offset(sections, name_rva))
                if dll_name:
                    delay_imports.append(dll_name)
            off += 32

    return {
        "path": str(exe_path),
        "arch": arch,
        "direct_imports": sorted(set(direct_imports), key=str.lower),
        "delay_imports": sorted(set(delay_imports), key=str.lower),
    }


def _is_forbidden(dll_name: str) -> bool:
    low = dll_name.lower()
    if low in FORBIDDEN_VIBLIVION_IMPORTS:
        return True
    return any(low.startswith(pref) for pref in FORBIDDEN_PREFIXES)


def audit_viblivion_exe(exe_path: Path, runtime_dir: Path | None = None) -> dict[str, Any]:
    """Audit a viblivion executable for 64-bit cleanliness, forbidden imports, and isolated runtime DLLs."""
    parsed = parse_pe_imports(exe_path)
    all_imports = sorted(set(parsed["direct_imports"]) | set(parsed["delay_imports"]), key=str.lower)
    forbidden_found = [d for d in all_imports if _is_forbidden(d)]

    if runtime_dir is None:
        runtime_dir = exe_path.parent / "viblivion"

    runtime_dlls = (
        sorted(p.name for p in runtime_dir.glob("*.dll")) if runtime_dir.is_dir() else []
    )
    missing_runtime: list[str] = []
    for req in ("SDL2.dll", "OpenAL32.dll"):
        if not (runtime_dir / req).is_file():
            missing_runtime.append(req)

    # Delay-load SDL2/OpenAL/FFmpeg so SetDllDirectories isolates them from game-dir 32-bit DLLs.
    direct_low = {d.lower() for d in parsed["direct_imports"]}
    unisolated = [
        d for d in ("SDL2.dll", "OpenAL32.dll") if d.lower() in direct_low
    ]

    ok = parsed["arch"] == "x64" and not forbidden_found and not unisolated
    return {
        "ok": ok,
        "arch": parsed["arch"],
        "direct_imports": parsed["direct_imports"],
        "delay_imports": parsed["delay_imports"],
        "forbidden_imports": forbidden_found,
        "unisolated_direct_imports": unisolated,
        "runtime_dir": str(runtime_dir),
        "runtime_dlls": runtime_dlls,
        "missing_runtime_dlls": missing_runtime,
    }
