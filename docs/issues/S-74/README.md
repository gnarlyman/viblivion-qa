# S-74: `TESDataHandler::CompileFiles` Off-by-One `>= 0xFF` Post-Increment Check Rejects Valid 255th Plugin Slot (`0xFE`) via Silent `ExitProcess(0)`

| Field | Value |
|---|---|
| **ID** | `S-74` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-006` (`MOD_LIMITS`, `BUFFER_ARITHMETIC`) |
| **Severity** | `MEDIUM` |
| **PR Relation** | `COVERED_BY_OPEN_PR(#71)` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`TESDataHandler::pFileIndex[255]` (`TESDataHandler.h:384`) and `TESDataHandler::GetCompiledFile` (`index <= 0xFE`, `TESDataHandler.cpp:2144`) define 255 valid plugin compile slots (`0x00..0xFE`, reserving `0xFF` for runtime forms starting at `0xFF000800`). In `TESDataHandler::CompileFiles` (`TESDataHandler.cpp:1138-1141`), the loop writes `loadedFiles[iNumCompile] = pfile`, post-increments `iNumCompile++`, and immediately checks `if (iNumCompile >= 0xFF) Error(...)`. When 255 valid plugins (`0x00..0xFE`) are enabled, storing slot `254` (`0xFE`) increments `iNumCompile` to `255` (`0xFF`) and triggers `MessageHandler::Error()` (`MessageHandler.cpp:284-293`), which silently terminates `Oblivion64.exe` via `ExitProcess(0)` with no log or dialog.

## Chronological Witness (`T0..Tk`)
- **T0 (`Main.cpp:3259`):** `Main::Init` loads `Plugins.txt` with `Oblivion.esm` + 254 `.esp` plugins (255 total) and calls `CompileFiles(false, false)`.
- **T1 (`src/TESShared/TESDataHandler.cpp:1138-1139`):** On the 255th plugin (`iNumCompile == 254`), `loadedFiles[254] = pfile` is stored and `iNumCompile` increments to `255`.
- **T2 (`src/TESShared/TESDataHandler.cpp:1140-1141`):** `iNumCompile >= 0xFF` holds (`255 >= 255`), invoking `Error("Too many selected files to compile!")`.
- **T3 (`src/TESShared/MessageHandler.cpp:292`):** `MessageHandler::Error` calls `ExitProcess(0)` silently.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Enable `Oblivion.esm` + 254 minimal `.esp` files in `Plugins.txt` and launch `Oblivion64.exe`; confirm silent `ExitProcess(0)` before main menu vs normal main-menu load at 254 total plugins.

## Proposed Fix & Ripple Surface
- Check `iNumCompile >= 0xFF` (or widened capacity in PR `#71`) **before** writing `loadedFiles[iNumCompile]` in both the main loop (`TESDataHandler.cpp:1138`) and `pActiveFile` block (`TESDataHandler.cpp:1149`), log a diagnostic warning, and break/return cleanly instead of falling through without bounds protection.

- **Audit Unit / Packet:** `AU-1A-2` / `PKT-au1a2-01` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
