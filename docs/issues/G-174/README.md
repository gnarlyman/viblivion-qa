# G-174: `Main::DisplayDebugText` Stack Buffer Overflow (`char acText[200]`) via `sdt 0` / `tdt`

| Field | Value |
| --- | --- |
| **ID** | `G-174` (promoted from [`S-51`](../S-51/README.md)) |
| **Domain** | Game Issue (`viblivion`) / Buffer Overflow (`PB-004`) |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Runtime-confirmed `0xC0000409` on `origin/main` @ `81c0ecd` (Build `#355`)** |
| **Root Cause** | `src/Oblivion/Misc/Main.cpp:1733-1736, 1765, 2019, 2106, 2128-2150` |

## Evidence

- **Run:** `vib_run_13841` (Build `#355` `static-audit-81c0ecd`, `--guard-heap 0`, `frames_run=209`, `wall_seconds=26.15 s`, `clean_quit=false`)
- **Exception:** `exit_code=3221226505` (**`0xC0000409`** `STATUS_STACK_BUFFER_OVERRUN`, `params=['0x2']`)
- **Crash Dump:** `E:\ViblivionQA\dumps\Oblivion64.exe.30492.dmp` (`1017.1 MB`)
- **Symbolized Frame:** `rva+0x810dc5 [gs_report.c:220]` (minidump did not capture `rsp` memory)
- **`Harness.log` Tail:**
  ```
  102.549 con: > coc TestingHall
  102.569 con: GetStageDone >> 0.00
  102.569 con: GetStage >> 74.00
  103.499 con: > SetCellFullName TestingHall "AAAA...<220 'A' chars>...AAAA"
  103.499 con: > sdt 0
  103.499 con: > tdt
  103.499 con: Debug Text -> On
  ```
- **Analysis:** `Main::DisplayDebugText()` formats unbounded cell, actor, horse, sequence, and file names into a fixed `char acText[200]` stack buffer via `sprintf`/`strcat` (`Main.cpp:2019, 2106, 2128-2150`), triggering a `/GS` stack buffer overrun immediately upon rendering debug text for a 220-character cell name. Static audit also flagged unchecked `iDebugTextFont` indexing into `FontManager::Instance()->pFont[iDebugTextFont.uValue.i - 1]`.

## Standalone Reproduction (`Oblivion64.exe` only, any save or new game)

1. Launch `Oblivion64.exe` and load any save (or start a new game).
2. Open the console (`` ` ``) and execute:
   ```
   coc TestingHall
   SetCellFullName TestingHall "<220 'A' characters>"
   sdt 0
   tdt
   ```
3. Close the console (`` ` ``) or let a frame render.
4. **Actual result:** Immediate `/GS` stack buffer overrun crash (`0xC0000409`).

## Proposed Fix

Enlarge `acText` (e.g., `char acText[1024]`), replace all `sprintf`/`strcat` writes into `acText` with `snprintf`, clamp `iFontIndex` to `[0, 4]` (returning early if `!pFont`), and null-check `GetHorse()->GetCurrentAIProcess()`.
