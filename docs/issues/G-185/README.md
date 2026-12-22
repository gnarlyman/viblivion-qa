# G-185: `PlayerCharacter::LoadGame` Unchecked `pchargenskilluses` `ccount` 936-Byte Heap Buffer Overflow

| Field | Value |
| --- | --- |
| **ID** | `G-185` (promoted from [`S-137`](../S-137/README.md)) |
| **Domain** | Game Issue (`viblivion`) / Save Deserialization Heap Overflow (`PB-004`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Runtime-confirmed `0xC0000005` write AV on `origin/main` @ `81c0ecd` (Build `#1` on `D:\StaticAudit\vibqa`)** Captured during the [H-511](../H-511/README.md) game-data outage; this crash path does not use the missing folders. Clean-install rerun pending. |
| **Root Cause** | `src/Oblivion/AI/PlayerCharacter.cpp:1822-1823, 3080-3090, 4430` |

## Evidence

- **Run:** `vib_run_14` (`VIBQA_HOME=D:\StaticAudit\vibqa`, Build `#1` `static-audit-81c0ecd`, `guard_heap=1`, `frames_run=90`, `reached_world=false`, `wall_seconds=69.45 s`, `clean_quit=false`)
- **Save State:** `weye.ess` patched on `PlayerCharacter` (`0x14`) record `@159448` (`ccount` relative offset `1842`: `0x15 -> 0xFF`, `csize 3007 -> 3943`, `form_ids_off 952986 -> 953922`, `+936` `'A'` bytes)
- **Exception:** `exit_code=3221225477` (**`0xC0000005`**, `params=['0x1', '0x26a33adc000']` — **write AV** onto page-heap guard page)
- **Crash Dump:** `F:\ViblivionQA\dumps\Oblivion64.exe.29748.dmp` (`4501.5 MB`, `MOD: D:\StaticAudit\vibqa\sandboxes\vib_run_14\Oblivion64.exe`)
- **Symbolized Fault:** `rva+0x8e5e6c [memcpy.asm:345]` (called via `LoadGameData(pchargenskilluses, ccount * 4)` while `pchargenskilluses` remained the pre-allocated 84-byte `new float[0x15]` buffer)
- **`Harness.log`:** `100.183 main menu up` (crashed immediately during save load)

## Standalone Reproduction (`Oblivion64.exe` only)

1. Take any Oblivion `.ess` save (version `>= 0x63`, e.g. any vanilla save) and patch it with [`repro/patch_w7s137_ess.py`](repro/patch_w7s137_ess.py):
   ```
   python patch_w7s137_ess.py input.ess overflow.ess
   ```
2. Copy `overflow.ess` into `Saves\`.
3. Launch `Oblivion64.exe` (with Windows page heap enabled via `gflags` / Application Verifier so the overflow faults immediately on the guard page) and load `overflow.ess`.
4. **Actual result:** Immediate `0xC0000005` heap write access violation inside `memcpy` while deserializing the `PlayerCharacter` (`0x14`) record.

## Proposed Fix

Validate `ccount <= 0x15` (or read at most `std::min<UInt32>(ccount, 0x15)` floats and skip any excess bytes cleanly) in `PlayerCharacter::LoadGame` instead of assuming `pchargenskilluses` is null and matches `ccount`.
