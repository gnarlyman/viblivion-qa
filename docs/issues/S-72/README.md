# S-72: Stack Buffer Overflows in `SaveStats::PrintStats` and `TESSaveLoadGame::DisplayDebugText` via Unbounded `BuildChangesString`

| Field | Value |
|---|---|
| **ID** | `S-72` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-004` (`BUFFER_ARITHMETIC`) |
| **Severity** | `MEDIUM` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`TESSaveLoadGame::BuildChangesString(char* apString, ...)` (`TESSaveLoadGame.cpp:7961-8330`) appends flag descriptions using unbounded `strcat`, overflowing fixed stack buffers in both of its callers:
1. `TESSaveLoadGame::DisplayDebugText` (`TESSaveLoadGame.cpp:4909-4910`, reachable via console `sdt 29` + `tdt` at `Main.cpp:2330`) passes `char acBuffer[500]` with `abVerbose = true`. For `Character` (`0x32`), verbose flag strings sum to `893 + 1 = 894` bytes, overflowing `acBuffer[500]` at ~17 flags.
2. `SaveStats::PrintStats` (`TESSaveLoadGame.cpp:727-793`, reachable via console `save <name> 1` at `TESScriptFunctions.cpp:656`) passes `char changesString[500]` with `abVerbose = false`, where `CHANGES_APPEND_PADDED()` pads every set flag to `>= 26` chars (`20` flags = `521` bytes > `500`, max `~780` bytes), and then executes `sprintf(message, "  %08X %5i %08X %2i %-40s- %s\r\n", ..., pname, changesString)` (`>= 74` overhead bytes + unbounded `%-40s` `pname`) into `char message[520]`, overflowing `message[520]` at `18` flags (`542` bytes) or fewer with a `>40`-char `pname`.

## Chronological Witness (`T0..Tk`)
- `T0`: A `Character` accumulates `>= 18` change flags in `m_pChanges`.
- `T1` (`TESScriptFunctions.cpp:656` -> `TESSaveLoadGame.cpp:779,792`): Console `save stattest 1` invokes `SaveStats::PrintStats`, overflowing `message[520]` (at 18+ flags / long `pname`) and `changesString[500]` (at 20+ flags).
- `T2` (`Main.cpp:2330` -> `TESSaveLoadGame.cpp:4909-4910`): Console `prid <refid>`, `sdt 29`, `tdt` invokes `TESSaveLoadGame::DisplayDebugText`, overflowing `acBuffer[500]`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Flags / Env:** Unmodified `Oblivion64.exe` (`--guard-heap 1`).
- **Steps:** Mutate 18–20+ properties on an NPC via console (`moveto player`, `setscale`, `additem`, `equipitem`, `damageav`, `modav`, `cast`, `moddisposition`, `setcrimegold`, `setinvestmentgold`, `kill`/`resurrect`, `disable`/`enable`), then run (1) `prid <npc>`, `sdt 29`, `tdt` and (2) `save stattest 1`.
- **Oracle:** Deterministic `0xC0000409` (`/GS` stack buffer overrun) crash in `DisplayDebugText` / `SaveStats::PrintStats`.

## Proposed Fix & Ripple Surface
- Pass explicit buffer size (`size_t auiMaxLen`) into `BuildChangesString` using bounded append (`snprintf` / `strncat_s`), enlarge `acBuffer` and `changesString` to `>= 1024` bytes, and replace `sprintf(message, ...)` at `TESSaveLoadGame.cpp:792` with `snprintf` into a `>= 1280`-byte buffer (or `std::string`).

- **Audit Unit / Packet:** `AU-1A-1` / `PKT-au1a1b-10` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
- **Cross-Reference:** `SaveStats::PrintStats:718-722` `.txt` `lstrcatA` also noted in `[`S-68`](../S-68/README.md)` (`OVERLAPS_OPEN_PR(#144)_STILL_PRESENT`).
