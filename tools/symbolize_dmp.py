"""Report an x64 Oblivion64 WER exception and symbolized stack candidates.

Usage: python tools/symbolize_dmp.py dump.dmp path/to/Oblivion64.pdb
Needs Windows and the matching EXE next to its PDB. The exception is authoritative.
The following rows are aligned values on the exception thread's stack pointing
into the game image. They may include stale pointers and data, not just callers.
"""

from __future__ import annotations

import argparse
import ctypes
import mmap
import struct
from ctypes import wintypes
from pathlib import Path

EXCEPTION_STREAM = 6
MODULE_LIST_STREAM = 4
MEMORY_LIST_STREAM = 5
MEMORY64_LIST_STREAM = 9

SYMOPT_UNDNAME = 0x00000002
SYMOPT_LOAD_LINES = 0x00000010
SYMOPT_EXACT_SYMBOLS = 0x00000400


class _SymInfoW(ctypes.Structure):
    _fields_ = [
        ("SizeOfStruct", wintypes.ULONG),
        ("TypeIndex", wintypes.ULONG),
        ("Reserved", ctypes.c_uint64 * 2),
        ("Index", wintypes.ULONG),
        ("Size", wintypes.ULONG),
        ("ModBase", ctypes.c_uint64),
        ("Flags", wintypes.ULONG),
        ("Value", ctypes.c_uint64),
        ("Address", ctypes.c_uint64),
        ("Register", wintypes.ULONG),
        ("Scope", wintypes.ULONG),
        ("Tag", wintypes.ULONG),
        ("NameLen", wintypes.ULONG),
        ("MaxNameLen", wintypes.ULONG),
        ("Name", ctypes.c_wchar * 1024),
    ]


class _ImagehlpLineW64(ctypes.Structure):
    _fields_ = [
        ("SizeOfStruct", wintypes.DWORD),
        ("Key", ctypes.c_void_p),
        ("LineNumber", wintypes.DWORD),
        ("FileName", wintypes.LPWSTR),
        ("Address", ctypes.c_uint64),
    ]


def _streams(data):
    sig, _, count, offset = struct.unpack_from("<4sIII", data)
    if sig != b"MDMP":
        raise ValueError("Expected a Windows minidump")
    return {kind: rva for kind, _, rva in struct.iter_unpack("<III", data[offset : offset + 12 * count])}


def _memory(data, streams):
    """Yield captured VA, length and dump offset for standard and full memory streams."""
    if MEMORY_LIST_STREAM in streams:
        pos = streams[MEMORY_LIST_STREAM]
        (count,) = struct.unpack_from("<I", data, pos)
        for i in range(count):
            yield struct.unpack_from("<QII", data, pos + 4 + i * 16)
    if MEMORY64_LIST_STREAM in streams:
        pos = streams[MEMORY64_LIST_STREAM]
        count, offset = struct.unpack_from("<QQ", data, pos)
        for i in range(count):
            start, size = struct.unpack_from("<QQ", data, pos + 16 + i * 16)
            yield start, size, offset
            offset += size


def _read(data, ranges, addr, length):
    # A small stack often ends before RSP + length. Keep the available prefix.
    for start, size, offset in ranges:
        delta = addr - start
        if 0 <= delta < size:
            return data[offset + delta : offset + min(delta + length, size)]
    return b""


def _image(data, pos, exe):
    (count,) = struct.unpack_from("<I", data, pos)
    for i in range(count):
        mod = pos + 4 + 108 * i
        base, size, _, timestamp, name = struct.unpack_from("<QIIII", data, mod)
        (length,) = struct.unpack_from("<I", data, name)
        path = data[name + 4 : name + 4 + length].decode("utf-16le")
        if Path(path).name.lower() != "oblivion64.exe":
            continue
        cv_size, cv = struct.unpack_from("<II", data, mod + 76)
        rsds = data[cv : cv + 24]
        (pe,) = struct.unpack_from("<I", exe, 0x3C)
        if (
            exe[pe : pe + 4] != b"PE\0\0"
            or struct.unpack_from("<H", exe, pe + 4)[0] != 0x8664
            or timestamp != struct.unpack_from("<I", exe, pe + 8)[0]
            or size != struct.unpack_from("<I", exe, pe + 80)[0]
            or cv_size < 24
            or not rsds.startswith(b"RSDS")
            or rsds not in exe
        ):
            raise ValueError("EXE does not match the dump's x64 image and CodeView identity")
        (n,) = struct.unpack_from("<H", exe, pe + 6)
        (optional,) = struct.unpack_from("<H", exe, pe + 20)
        sections = [struct.unpack_from("<III", exe, pe + 24 + optional + 40 * i + 12) for i in range(n)]
        return base, size, sections, rsds
    raise ValueError("Oblivion64.exe is missing from the dump")


def report(data, exe, exe_path):
    streams = _streams(data)
    base, size, sections, rsds = _image(data, streams[MODULE_LIST_STREAM], exe)
    pdb_path = exe_path.with_suffix(".pdb")
    # DbgHelp loads a named PDB directly without checking it against the EXE.
    # The PDB info stream starts with version, signature, age, then GUID.
    with pdb_path.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as pdb:
        if pdb.find(rsds[20:24] + rsds[4:20]) < 0:
            raise ValueError("PDB age/GUID does not match the dump")
    ranges = list(_memory(data, streams))
    ex = streams[EXCEPTION_STREAM]
    tid, code, fault = struct.unpack_from("<I4xI12xQ", data, ex)
    ctx_size, ctx = struct.unpack_from("<II", data, ex + 160)
    if ctx_size < 256 or not base <= fault < base + size:
        raise ValueError("Expected an x64 exception in Oblivion64.exe")
    (rsp,) = struct.unpack_from("<Q", data, ctx + 0x98)
    dbghelp = ctypes.WinDLL("dbghelp")
    dbghelp.SymSetOptions(SYMOPT_UNDNAME | SYMOPT_LOAD_LINES | SYMOPT_EXACT_SYMBOLS)
    h = wintypes.HANDLE(0x1337BEEF)
    dbghelp.SymInitializeW.argtypes = [wintypes.HANDLE, wintypes.LPCWSTR, wintypes.BOOL]
    dbghelp.SymInitializeW.restype = wintypes.BOOL
    dbghelp.SymLoadModuleExW.argtypes = [
        wintypes.HANDLE,
        wintypes.HANDLE,
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
        ctypes.c_uint64,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]
    dbghelp.SymLoadModuleExW.restype = ctypes.c_uint64
    dbghelp.SymFromAddrW.argtypes = [
        wintypes.HANDLE,
        ctypes.c_uint64,
        ctypes.POINTER(ctypes.c_uint64),
        ctypes.POINTER(_SymInfoW),
    ]
    dbghelp.SymFromAddrW.restype = wintypes.BOOL
    dbghelp.SymGetLineFromAddrW64.argtypes = [
        wintypes.HANDLE,
        ctypes.c_uint64,
        ctypes.POINTER(wintypes.DWORD),
        ctypes.POINTER(_ImagehlpLineW64),
    ]
    dbghelp.SymGetLineFromAddrW64.restype = wintypes.BOOL
    dbghelp.SymCleanup.argtypes = [wintypes.HANDLE]

    if not dbghelp.SymInitializeW(h, str(exe_path.parent), False):
        raise RuntimeError("SymInitializeW failed")
    try:
        loaded = dbghelp.SymLoadModuleExW(h, None, str(pdb_path), None, base, size, None, 0)
        if not loaded:
            raise RuntimeError(f"SymLoadModuleExW failed for {pdb_path}")

        def describe(va):
            rva = va - base
            match = "N/A"
            for start, raw_size, offset in sections:
                delta = rva - start
                if 0 <= delta <= raw_size - 16:
                    chunk = _read(data, ranges, va, 16)
                    if len(chunk) == 16:
                        match = "OK" if chunk == exe[offset + delta : offset + delta + 16] else "DIFF"
                    break
            si = _SymInfoW()
            # SYMBOL_INFOW includes a one-character name and trailing x64 padding.
            si.SizeOfStruct = (_SymInfoW.Name.offset + ctypes.sizeof(ctypes.c_wchar) + 7) & ~7
            si.MaxNameLen = 1024
            disp = ctypes.c_uint64()
            symbol = "?"
            if dbghelp.SymFromAddrW(h, va, ctypes.byref(disp), ctypes.byref(si)):
                symbol = f"{si.Name}+0x{disp.value:x}"
            elif va == fault:
                raise RuntimeError("Fault symbol unavailable. Check the matching PDB and EXE.")
            line = _ImagehlpLineW64()
            line.SizeOfStruct = ctypes.sizeof(line)
            loc = ""
            if dbghelp.SymGetLineFromAddrW64(h, va, ctypes.byref(wintypes.DWORD()), ctypes.byref(line)):
                loc = f" {Path(line.FileName).name}:{line.LineNumber}"
            return f"rva 0x{rva:x} [bytes={match}] {symbol}{loc}"

        label = "ExceptionCode.EXCEPTION_ACCESS_VIOLATION" if code == 0xC0000005 else f"0x{code:08x}"
        print(f"code {label} at {describe(fault)}")
        stack = _read(data, ranges, rsp, 0x4000)
        if not stack:
            raise ValueError(f"No captured stack for exception thread {tid}")
        for off in range(0, len(stack) - 7, 8):
            (va,) = struct.unpack_from("<Q", stack, off)
            if base <= va < base + size:
                print(f"  [0x{off:04x}] {describe(va)}")
    finally:
        dbghelp.SymCleanup(h)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dump", type=Path)
    parser.add_argument("image", type=Path, help="Oblivion64.exe or its adjacent PDB")
    args = parser.parse_args()
    exe = args.image.resolve().with_suffix(".exe")
    if not exe.with_suffix(".pdb").is_file():
        parser.error("Matching PDB required next to the EXE")
    print(f"== {args.dump}")
    with args.dump.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as data:
        report(data, exe.read_bytes(), exe)


if __name__ == "__main__":
    main()
