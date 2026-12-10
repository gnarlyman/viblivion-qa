# ~~G-11 (`P1`): `Font::PrepText` `SInt32` Pointer Truncation on `&Control;` Keybind Tags~~

| Field | Value |
|---|---|
| **ID** | `G-11` |
| **Domain** | Game Issue |
| **Category / Title** | 64-bit / x64 Pointer Truncation (`Font::PrepText`) |
| **Status** | ~~**MERGED ON `main` (PR #50 (`18997ed`))**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Compared `Setting*` pointers directly (`#ifdef TES4_PTR64`) instead of `SInt32` truncation; verified `s_books_scrolls_keybind_tags` `--high-va --guard-heap 2` (`V#846`, `10/10` shots)

## Evidence & References

[PR #50](https://github.com/new-coke/viblivion/pull/50) (`fix/x64-pointer-truncations`) / `V#846`

## Detailed Notes (Section B — Open Game Issues (PRs `#40..#57` Opened Upstream))

### G-11 (`P1`): `Font::PrepText` `SInt32` Pointer Truncation on `&Control;` Keybind Tags
- **Domain & Classification:** **Game Issue** (`viblivion`) — *64-bit / x64 Pointer Truncation (UI / Keybind Entity Substitution)*
- **Status:** **OPEN UPSTREAM — [PR #50](https://github.com/new-coke/viblivion/pull/50) (`fix/x64-pointer-truncations`, `b27`/`b28` Verified)**
- **Root Cause (`file:line`):**
  - In [Font.cpp:613-621](https://github.com/new-coke/viblivion/blob/main/src/Oblivion/Interface/Font.cpp#L613-L621), `Font::PrepText` resolves `&Control;` tags by looking up `pEntitySetting` in `SettingT<GameSettingCollection>::stCollection.SettingsA` and comparing `SInt32 iEntity = (SInt32)(uintptr_t)pEntitySetting;` (`L615`) against `(SInt32)(uintptr_t)psUserActions[iindex]` (`L619`). Truncating 64-bit `Setting*` pointers to signed 32-bit `SInt32` can falsely match the wrong entry in `psUserActions[0..0x1C]` if two `Setting*` pointers above `4 GiB` share low 32 bits.
- **Standalone In-Game Reproduction / Verification (`Oblivion64.exe` only):**
  - Verified directly at [Font.cpp:615-621](https://github.com/new-coke/viblivion/blob/main/src/Oblivion/Interface/Font.cpp#L615-L621) (`vibqa audit-x64` `PTR_TRUNC_CAST`). Triggered in `Oblivion64.exe` when rendering HUD/tutorial prompts containing `&Activate;` / `&Forward;` while `GameSettingCollection` `Setting*` pointers reside above `4 GiB` with colliding low 32-bit addresses.
- **Local Fix & Verification (`5f61039`, No PR Opened):** Compared full `Setting*` pointers directly (`Font.cpp:615-631`) under `#ifdef TES4_PTR64`; verified on `s_books_scrolls_keybind_tags` `--high-va --guard-heap 2` (`V#846`, `10/10` shots, `exit=0`).
