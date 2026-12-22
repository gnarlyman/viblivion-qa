# G-179: `TESDataHandler::BuildFileList` Startup Infinite Loop on Self-Referential / Cyclic `.esm` in `Data\`

| Field | Value |
| --- | --- |
| **ID** | `G-179` (promoted from [`S-81`](../S-81/README.md)) |
| **Domain** | Game Issue (`viblivion`) / Plugin Loading Hang (`PB-006`) |
| **PR Relation** | `OVERLAPS_OPEN_PR(#147, #148)_STILL_PRESENT` |
| **Status** | **OPEN — Runtime-confirmed startup hang on `origin/main` @ `81c0ecd` (Build `#355`)** |
| **Root Cause** | `src/TESShared/TESDataHandler.cpp:1028-1051` (`BuildFileList`) |

## Evidence

- **Run:** `vib_run_13849` (Build `#355` `static-audit-81c0ecd`, `--guard-heap 0`, `frames_run=0`, `status=timeout`, `wall_seconds=35.67 s`, `clean_quit=false`)
- **Plugin State:** `W6S81SelfMaster.esm` (`97` bytes, `TES4` master flag `0x01`, `MAST="W6S81SelfMaster.esm"`) placed in `Data\` **unchecked** (NOT in `Plugins.txt`)
- **Analysis:** `BuildFileList` runs before `Plugins.txt` / `CompileFiles()` (`ApplyLoadOrder` in PR `#148`) and reorders every `.esm` in `Data\` without skipping self-masters or bounding cycles, spinning forever at startup.

## Standalone Reproduction (`Oblivion64.exe` only)

1. Generate the 97-byte master plugin using [`repro/build_w6s81_esm.py`](repro/build_w6s81_esm.py):
   ```
   python build_w6s81_esm.py W6S81SelfMaster.esm
   ```
2. Copy `W6S81SelfMaster.esm` into `Data\` (**do not** add it to `Plugins.txt`).
3. Launch `Oblivion64.exe`.
4. **Actual result:** Process hangs permanently at startup (`0` frames rendered) before reaching the main menu, even though the `.esm` is disabled.

## Proposed Fix

Skip `pmaster == pfile` and bound per-node promotions / run cycle detection directly inside `TESDataHandler::BuildFileList`.
