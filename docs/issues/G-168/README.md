# G-168: `ExtraDataList::InitLoadGame` omits `RemovePoison()` on unresolved `ExtraPoison` FormID (`0xC0000005` in `SaveGame`)

| Field | Value |
| --- | --- |
| **ID** | `G-168` (promoted from [`S-3`](../S-3/README.md)) |
| **Domain** | Game Issue (`viblivion`) / Save & Load Swizzle (Vanilla defect) |
| **Status** | **FIX PR OPEN ([`gnarlyman/viblivion#44`](https://github.com/gnarlyman/viblivion/pull/44)) — Runtime-confirmed on `origin/main` @ `81c0ecd` (Build `#355`)** |
| **Root Cause** | `src/TESShared/ExtraDataList.cpp:5955-5965, 1046-1054` |

## Evidence

- **Phase 1 (with `S3MissingPoison.esp`):** `vib_run_13798` applied `0B000800` poison (`player.GetEquippedWeaponPoison = 184551424.0000`) to `Iron Dagger` (`00019171`) and saved `s3_poison.ess` (`977,508 B`).
- **Phase 2 (without `S3MissingPoison.esp`):** `vib_run_13800` (Build `#355` `static-audit-81c0ecd`, `--guard-heap 0`, frame `277`, `26.17 s`)
- **Crash:** `exit_code = 0xC0000005` null read (`params=['0x0', '0x10']`)
- **Dump:** `E:\ViblivionQA\dumps\Oblivion64.exe.13628.dmp` (`1.0 GB`)
- **Symbolized Stack:**
  - `rva+0x87da3` `ExtraDataList.cpp:1053`
  - `rva+0x8843c` `ExtraDataList.cpp:1198`
  - `rva+0xe6014` `TESSaveLoadGame.cpp:545`
  - `rva+0x171475` `TESObjectREFR.cpp:4612`
  - `rva+0xe5b21` `TESSaveLoadGame.cpp:1030`

## Standalone Reproduction (`Oblivion64.exe` only, any save or new game)

1. Generate the minimal poison plugin using [`repro/build_s3_esp.py`](repro/build_s3_esp.py) against `Oblivion.esm` (defines one `ALCH` poison `xx000800` cloned from `TestPoison` `000008AC`).
2. Enable `S3MissingPoison.esp`, launch `Oblivion64.exe`, load any save, and run in console:
   ```
   player.additem 00019171 1
   player.equipitem 00019171
   player.additem <modIdx>000800 1
   player.SetEquippedWeaponPoison <modIdx>000800
   save s3_poison
   ```
3. Disable `S3MissingPoison.esp`, relaunch `Oblivion64.exe`, load `s3_poison`, and run:
   ```
   save s3_poison_after
   ```
4. **Actual result:** Immediate `0xC0000005` null dereference (`0x10`) at `ExtraDataList.cpp:1053`.

## Proposed Fix

Add `else RemovePoison();` in `ExtraDataList::InitLoadGame:5960` (matching sibling `ExtraReferencePointer`) and null-guard `SaveGame:1048-1053`.
