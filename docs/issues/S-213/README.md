# Pre-existing cross-platform findings on upstream `new-coke/viblivion:main`

Identified during the cross-platform audit of `gnarlyman/viblivion#117` (`origin/main..19db1500`). All three items below are **pre-existing on upstream `new-coke/viblivion:main`** (untouched since `origin/main`) and are tracked here separately so fork PR stacks only carry fixes for their own changes.

## 1. Out-of-tree CWD vs `GetOblivionDirectory()` mismatch & `MAX_PATH` truncation (`H-2`)
- **Files:** `src/OBSE/Utilities.cpp:150-181`, `src/Port/Posix/MainPosix.cpp:20-31`
- **Platforms:** Linux, macOS
- **Details:** `MainPosix.cpp:22` keeps the caller's CWD when `./Data` exists (e.g., running `/path/to/build/Oblivion` from `/path/to/game/`), but `GetOblivionDirectory()` derives from `GetModuleFileNameA` (`/path/to/build/`). On out-of-tree launches, OBSE INI/asset discovery looks in `build/Data/` instead of `./Data/`. `oblivionPathBuf[MAX_PATH]` (`260`) also truncates or fails on deep macOS/Linux paths (`_NSGetExecutablePath` / `readlink`).
- **Suggested fix:** Under `#ifndef _WIN32` in `GetOblivionDirectory()`, prefer `./Data` in CWD before falling back to `GetModuleFileNameA`, and widen `oblivionPathBuf` to `PATH_MAX` (`4096`).

## 2. Switch `sdmc:/` and `romfs:/` prefixes bypass `FilesPosix.cpp` case-folding & `UnderData()` (`M-2`)
- **Files:** `src/Port/Posix/FilesPosix.cpp:47, 181-218, 966`
- **Platforms:** Nintendo Switch (`NX`)
- **Details:** `Resolve()` strips only 1-letter Windows drive prefixes (`C:`), not multi-letter devoptab schemes (`sdmc:/`, `romfs:/`). As a result, `Lookup()` fails on `"sdmc:"` at component 0, setting `bMissing = true` and disabling case-folding and `UnderData()` caching for absolute Switch paths (including `GetOblivionDirectory()` outputs).
- **Suggested fix:** Preserve `sdmc:/` and `romfs:/` roots in `Resolve()` before iterating path components, and recognize `sdmc:/switch/oblivion/data` in `UnderData()`.

## 3. Unaligned 16-bit bytecode read in `GameAPI.cpp` (and `Hooks_Script.cpp`) (`H-4b` / `H-4c`)
- **Files:** `src/OBSE/GameAPI.cpp:361`, `src/OBSE/Hooks_Script.cpp:49, 168`
- **Platforms:** Switch (ARMv8), macOS (ARM64), Linux (`aarch64` / Clang `-O2` / UBSan)
- **Details:** Direct `*(UInt16*)` / `*(UInt32*)` casts on packed OBSE script bytecode pointers (`scriptData` / `startPtr`), unlike `ExpressionEvaluator.cpp` which uses `memcpy`. Pre-existing verbatim on `origin/main`.
- **Suggested fix:** Replace with `memcpy`-based `ReadUnaligned<T>` / `WriteUnaligned<T>` helpers.
