# G-188: `PrintActorInfo` (`sdt 9`) `char[200]` Stack Buffer Overrun via `SetActorFullName`

| Field | Value |
| --- | --- |
| **ID** | `G-188` (promoted from [`S-130`](../S-130/README.md)) |
| **Domain** | Game Issue (`viblivion`) / Stack Buffer Overrun (`PB-004`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Runtime-confirmed `0xC0000409` on `origin/main` @ `81c0ecd` (Build `#1` on `D:\StaticAudit\vibqa`)** Captured during the [H-511](../H-511/README.md) game-data outage; this crash path does not use the missing folders. Clean-install rerun pending. |
| **Root Cause** | `src/Oblivion/AI/Actor.cpp:14166, 14180` (`PrintActorInfo`) |

## Evidence

- **Run:** `vib_run_3` (`VIBQA_HOME=D:\StaticAudit\vibqa`, Build `#1` `static-audit-81c0ecd`, `guard_heap=0`, `frames_run=197`, `wall_seconds=31.48 s`, `clean_quit=false`)
- **Exception:** `exit_code=3221226505` (**`0xC0000409`** `STATUS_STACK_BUFFER_OVERRUN`, `params=['0x2']`)
- **Crash Dump:** `F:\ViblivionQA\dumps\Oblivion64.exe.21792.dmp` (`854.7 MB`, `MOD: D:\StaticAudit\vibqa\sandboxes\vib_run_3\Oblivion64.exe`)
- **Symbolized Fault:** `rva+0x810dc5 [gs_report.c:220]`
- **`Harness.log` Tail:**
  ```
  102.549 con: > coc TestingHall
  103.299 con: > player.SetActorFullName "<220 'A' characters>"
  103.299 con: > prid 14
  103.299 con: > sdt 9
  103.299 con: > tdt
  103.299 con: Debug Text -> On
  ```

## Standalone Reproduction (`Oblivion64.exe` only, any save or new game)

1. Launch `Oblivion64.exe` and load any save (or start a new game).
2. Open the console (`` ` ``) and execute:
   ```
   coc TestingHall
   player.SetActorFullName "<220 'A' characters>"
   prid 14
   sdt 9
   tdt
   ```
3. **Actual result:** Immediate `0xC0000409` (`STATUS_STACK_BUFFER_OVERRUN`) when debug text renders `PrintActorInfo` (`sprintf` overflows `char acBuffer[200]`).

## Proposed Fix

Replace `sprintf` / `strcpy` with `snprintf(..., sizeof(buf), ...)` in `PrintActorInfo` (`Actor.cpp:14166, 14180`) and sibling sites `Actor::Kill` (`:14338-14339`) and `Actor::SpeakSoundFunction` (`:14690-14691`).
