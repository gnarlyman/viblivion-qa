# S-156: CombatController::DisplayDebugText x64 BSStringT Varargs Mismatch & 200-Byte Stack Buffer Overflows

| Field | Value |
|---|---|
| **ID** | `S-156` |
| **Domain** | Game Issue (`viblivion`) / `64-bit / x64` |
| **Rule / Axes** | `PB-005`, `PB-004` (`X64_PORT_ABI`, `BUFFER_ARITHMETIC`) |
| **Severity** | `MEDIUM` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN_REPRO_DEFERRED** — `vib_run_22` (`@spawn` directive parse error), `vib_run_25` (`exit=0`, `frames_run=600`, `startcombat player` + `sdt 6` + `tdt` with 220-char player name did not trigger `CombatController::DisplayDebugText:2498`). |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`CombatController::DisplayDebugText` (`src/Oblivion/AI/CombatController.cpp:2285-2286`) passes `MagicItem::GetCannotCastString(...)` — which returns a 16-byte non-trivial `BSStringT<char>` by value — directly to variadic `sprintf("Selected Spell: %s Cannot Cast: %s", ...)` without `.String()`. On Windows x64 MSVC ABI, structs > 8 bytes / non-trivial types are passed to `...` by address (`&temp_BSStringT`), causing `sprintf` to read the raw binary bytes of `temp_BSStringT.m_data` as a C-string instead of dereferencing `m_data`. In addition, `CombatController::DisplayDebugText` (`:2281, :2285, :2498`) and `CombatController::DisplayMagicDebugText` (`:2094, :2099`) format unbounded spell, enchanted item, and combat-target actor names via `sprintf` into fixed `char acText[200]` / `char acBuffer[200]` stack buffers, causing a deterministic `/GS` `0xC0000409` crash on names >= 198 bytes.

## Chronological Witness (`T0..Tk`)
- **T0** (`src/Oblivion/Misc/Main.cpp:2311-2313`): Console `sdt 6` + `tdt` invokes `CombatController::DisplayDebugText`.
- **T1** (`src/Oblivion/AI/CombatController.cpp:2285-2286`): When `pPlayer->CheckCast(...)` is false, `sprintf` receives `&temp_BSStringT` for `%s`, printing raw pointer bytes on the HUD.
- **T2** (`src/Oblivion/AI/CombatController.cpp:2094,2099,2281,2285,2498`): Formatting a `>= 200`-char actor/spell/item name overflows `acText[200]` or `acBuffer[200]`, tripping `0xC0000409`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. From any save with a selected spell, run console: `player.setav magicka 0`, `prid 14`, `sdt 6`, `tdt` -> verify corrupted `Cannot Cast:` text.
2. Rename a combat target NPC to >= 210 chars (`SetActorFullName` / `SetName`), select the combatant (`prid <ref>`), and run `sdt 6` + `tdt` -> verify `0xC0000409` crash.

## Proposed Fix & Ripple Surface
- Call `.String()` on `GetCannotCastString(...)` at `CombatController.cpp:2286` (matching `Actor.cpp:4387` and `MagicCaster.cpp:840`).
- Replace unbounded `sprintf` calls into `acText[200]` and `acBuffer[200]` across `CombatController::DisplayDebugText` and `CombatController::DisplayMagicDebugText` with `snprintf(..., sizeof(...), ...)`.

- **Audit Unit / Packet:** `AU-1C-4-1` / `PKT-w81c4cc-05` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
