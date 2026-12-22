# G-178: `TESFile::NextGroup` / `GetNextForm` Unsigned 32-Bit Offset Wraparound Infinite Loop on `GRUP length=0`

| Field | Value |
| --- | --- |
| **ID** | `G-178` (promoted from [`S-80`](../S-80/README.md)) |
| **Domain** | Game Issue (`viblivion`) / Plugin Loading Hang (`PB-004`) |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Runtime-confirmed startup hang on `origin/main` @ `81c0ecd` (Build `#355`)** |
| **Root Cause** | `src/TESShared/TESFile.cpp:756-768, 1384, 1468-1470` (`NextGroup` / `GetNextForm` / `NextChunk`) |

## Evidence

- **Run:** `vib_run_13851` (Build `#355` `static-audit-81c0ecd`, `--guard-heap 0`, `frames_run=0`, `status=timeout`, `wall_seconds=35.82 s`, `clean_quit=false`)
- **Control:** `vib_run_13848` (identical `GRUP length=0` in a non-master `.esp` reached world in `14.08 s`, `exit_code=0`, because `FormGroupLoadsInGame` returns `true` for non-masters at `TESDataHandler.cpp:3365`)
- **Plugin State:** `W6S80ZeroGrup.esm` (`77` bytes, `TES4` master flag `0x01` + `GRUP` `length=0, groupType=9`, enabled in `Plugins.txt`)
- **Analysis:** `TESFile::NextGroup()` executes `m_currentform.length -= 0x14` (`0 - 0x14 = 0xFFFFFFEC`), and `GetNextForm()` adds `0xFFFFFFEC + 0x14 == 0`, seeking back to the same `GRUP` forever with `BS_ASSERT_LINE` compiled out.

## Standalone Reproduction (`Oblivion64.exe` only)

1. Generate the 77-byte master plugin using [`repro/build_w6s80_esm.py`](repro/build_w6s80_esm.py):
   ```
   python build_w6s80_esm.py W6S80ZeroGrup.esm
   ```
2. Place `W6S80ZeroGrup.esm` in `Data\` and enable it in `Plugins.txt`.
3. Launch `Oblivion64.exe`.
4. **Actual result:** Process hangs permanently at startup (`0` frames rendered) before reaching the main menu.

## Proposed Fix

Guard `if (m_currentform.length < 0x14)` in `TESFile::NextGroup` and use 64-bit offset arithmetic with strict forward-progress checks in `TESFile::GetNextForm` and `TESFile::NextChunk`.
