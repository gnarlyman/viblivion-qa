# G-182: Unscrubbed `ExtraAction::pActionRef` Causes `0xC0000005` UAF in `Script::GetActionRefFunction`

| Field | Value |
| --- | --- |
| **ID** | `G-182` (promoted from [`S-107`](../S-107/README.md)) |
| **Domain** | Game Issue (`viblivion`) / Use-After-Free (`PB-001`) |
| **PR Relation** | `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT` |
| **Status** | **OPEN — Runtime-confirmed `0xC0000005` UAF on `origin/main` @ `81c0ecd` (Build `#355`)** |
| **Root Cause** | `src/TESShared/TESObjectREFR.cpp:7804-7812`, `src/TESShared/Havok/TESTrapListener.cpp:608-611`, `src/TESShared/TESScriptFunctions.cpp:3418-3419, 470` |

## Evidence

- **Run:** `vib_run_13856` (Build `#355` `static-audit-81c0ecd`, `--guard-heap 1`, `frames_run=307`, `wall_seconds=97.75 s`, `clean_quit=false`; prior timeout-truncated attempt `vib_run_13852`)
- **Exception:** `exit_code=3221225477` (**`0xC0000005`**, `params=['0x0', '0x13231fccf80']` — read AV on page-heap-freed `TESObjectREFR`)
- **Crash Dump:** `E:\ViblivionQA\dumps\Oblivion64.exe.9628.dmp` (`5884.4 MB`, `MOD: vib_run_13856`)
- **Symbolized Fault:** `rva+0x19e038 [TESScriptFunctions.cpp:3419]` (`Script::GetActionRefFunction`)
- **`Harness.log` Tail (`vib_run_13852`, identical script):**
  ```
  104.183 con: > prid 0005B32E
  104.183 con: > Activate FF000903 1
  104.183 con: > GetActionRef
  104.183 con: GetActionRef >> (ff000903)
  104.183 con: > prid FF000903
  104.183 con: > Disable
  104.183 con: > coc TestingHall
  104.633 con: > pcb
  105.133 con: > prid 0005B32E
  105.133 con: > GetActionRef
  ```

## Standalone Reproduction (`Oblivion64.exe` only, any save or new game)

1. Launch `Oblivion64.exe` (with page-heap / `--guard-heap 1` for immediate deterministic AV) and load any save.
2. Open the console (`` ` ``) and run:
   ```
   player.moveto 0005B32E
   player.PlaceAtMe 00033568 1 0 0
   ```
   Note the spawned temporary `0xFFxxxxxx` RefID `<tmp>`.
3. Run:
   ```
   prid 0005B32E
   Activate <tmp> 1
   GetActionRef
   prid <tmp>
   Disable
   coc TestingHall
   pcb
   prid 0005B32E
   GetActionRef
   ```
4. **Actual result:** `0xC0000005` read access violation in `Script::GetActionRefFunction` (`TESScriptFunctions.cpp:3419`) reading the freed `TESObjectREFR`.

## Proposed Fix

Track `ExtraAction` holders (or store/validate a `FormID` via `TESForm::GetFormByNumericID`) and scrub `ExtraAction::pActionRef` when the referenced `TESObjectREFR` is destroyed.
