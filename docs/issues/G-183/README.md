# G-183: Unscrubbed `ExtraTravelHorse::pHorse` Causes `0xC0000005` UAF in OBSE `Cmd_GetTravelHorse_Execute`

| Field | Value |
| --- | --- |
| **ID** | `G-183` (promoted from [`S-106`](../S-106/README.md)) |
| **Domain** | Game Issue (`viblivion`) / Use-After-Free & OBSE (`PB-001`, `PB-011`) |
| **PR Relation** | `OVERLAPS_OPEN_PR(#71)_STILL_PRESENT` |
| **Status** | **FIX PR OPEN ([`gnarlyman/viblivion#48`](https://github.com/gnarlyman/viblivion/pull/48)) — Runtime-confirmed `0xC0000005` UAF on `origin/main` @ `81c0ecd` (Build `#355`) and `fork/main` @ `515fed2`; verified fixed on `899c181`** |
| **Root Cause** | `src/OBSE/Commands_MiscReference.cpp:91, 95-119`, `src/Oblivion/AI/ProcessLists.cpp:3604-3605` |

## Evidence

- **Run:** `vib_run_13857` (Build `#355` `static-audit-81c0ecd`, `--guard-heap 1`, `frames_run=277`, `wall_seconds=99.61 s`, `clean_quit=false`; prior timeout-truncated attempt `vib_run_13854`)
- **Exception:** `exit_code=3221225477` (**`0xC0000005`**, `params=['0x0', '0x2d9a5008f80']` — read AV on page-heap-freed `TESObjectREFR`)
- **Crash Dump:** `E:\ViblivionQA\dumps\Oblivion64.exe.17368.dmp` (`5996.7 MB`, `MOD: vib_run_13857`)
- **Symbolized Fault:** `rva+0x473aab [Commands_MiscReference.cpp:91]` (`Cmd_GetTravelHorse_Execute`)
- **`Harness.log` Tail (`vib_run_13854`, identical script):**
  ```
  103.699 con: > 00185FE1.SetTravelHorse FF0008FE
  103.699 con: > 00185FE1.GetTravelHorse
  103.699 con: > prid FF0008FE
  103.699 con: > Disable
  103.699 con: > coc TestingHall
  104.149 con: > pcb
  104.649 con: > 00185FE1.GetTravelHorse
  ```

## Standalone Reproduction (`Oblivion64.exe` only, any save or new game)

1. Launch `Oblivion64.exe` (with page-heap / `--guard-heap 1` for immediate deterministic AV) and load any save.
2. Open the console (`` ` ``) and run:
   ```
   player.moveto 00185FE1
   player.PlaceAtMe 00033568 1 0 0
   ```
   Note the spawned temporary `0xFFxxxxxx` RefID `<dyn>`.
3. Run:
   ```
   00185FE1.SetTravelHorse <dyn>
   prid <dyn>
   Disable
   coc TestingHall
   pcb
   00185FE1.GetTravelHorse
   ```
4. **Actual result:** `0xC0000005` read access violation in `Cmd_GetTravelHorse_Execute` (`Commands_MiscReference.cpp:91`) dereferencing freed `xHorse->pHorse->GetFormID()`.

## Proposed Fix

Guard `xHorse->pHorse` against `nullptr` in `Cmd_GetTravelHorse_Execute` / `Cmd_SetTravelHorse_Execute`, delegate writes to `ExtraDataList::SetTravelHorse` (validating horse/actor type or marking targeted), and scrub `ExtraTravelHorse` during reference destruction in `ReferDestructorNullOut`.
