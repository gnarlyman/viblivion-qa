# S-73: `TESSaveLoadGame::SaveHeader` `UInt8` Name-Length Wraparound Corrupts `.ess` Header & Lacks `GetParentCell()` Null Check

| Field | Value |
|---|---|
| **ID** | `S-73` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-004`, `PB-012` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`, `MOD_LIMITS`, `RAW_PTR_LIFETIME`) |
| **Severity** | `HIGH` |
| **PR Relation** | `OVERLAPS_OPEN_PR(#71)_STILL_PRESENT` |
| **Status** | **PROMOTED -> [`G-181`](../G-181/README.md)** (confirmed binary `.ess` `SaveHeader` `b'\x05AAAAA'` truncation in `vib_run_13850`, Build `#355`, `s101_cell_fullname.ess`; `OVERLAPS_OPEN_PR(#71)_STILL_PRESENT`) |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`TESSaveLoadGame::SaveHeader` (`TESSaveLoadGame.cpp:6861-6873, 6938-6947`) assigns `strlen(pPlayerName) + 1` and `strlen(pLocationName) + 1` into `UInt8` (`cPlayerNameLength`, `cLocationNameLength`) without clamping. When an `.esp` `FULL` subrecord or OBSE `SetName` produces a `>= 255`-char player or location name (`BSStringT<char>` holds up to `65,535` bytes), `cLength` wraps modulo `256`: at `255` chars it writes `0` bytes, and at `256+` chars it writes a truncated **non-NUL-terminated** prefix. On `origin/main`, `ReadSaveGameData` (`6123-6146`) leaves `LoadMenu`/`SaveMenu` stack buffers (`char pPlayername[0x12C]`) uninitialized or unterminated, causing `sprintf(TempString, ...)` (`LoadMenu.cpp:145`) stack overread/overflow; with open PR `#144` (which rejects `!length || !name[length - 1]`), `Oblivion64.exe` rejects its own freshly written `.ess` saves as corrupt. Additionally, `SaveHeader:6868` calls `pPlayer->GetParentCell()->GetFormEditorID()` without null-checking `GetParentCell()` (unlike `GenerateSaveGameFileName:4827`). *(Open PR `#71` modified `SaveHeader:6837` and `SavePluginList:4108`, leaving `6862, 6868, 6871` unfixed.)*

## Chronological Witness (`T0..Tk`)
- `T0`: `.esp` cell `FULL` or OBSE `SetName` sets a `260`-char location or player name.
- `T1` (`TESSaveLoadGame.cpp:6862,6871`): `SaveHeader` truncates `260 + 1` into `UInt8` (`cLength = 5`).
- `T2` (`TESSaveLoadGame.cpp:6938-6947`): `SaveHeader` writes `[0x05, 'A','A','A','A','A']` with no trailing `'\0'`.
- `T3` (`TESSaveLoadGame.cpp:6123-6146` -> `LoadMenu.cpp:145`): `ReadSaveGameData` reads 5 non-NUL bytes into uninitialized stack `char[0x12C]` (`origin/main` stack overread/overflow; PR `#144` rejects save as corrupt).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Flags / Env:** `--guard-heap 1` + minimal `.esp` defining interior cell `WrapTestCell` with a 260-char `FULL` name.
- **Steps:** `coc WrapTestCell`, run `save hdrwrap_260`, inspect header with `savescan`, and open `LoadMenu`.
- **Oracle:** `.ess` header contains wrapped `cLocationNameLength == 5` with no NUL terminator; `LoadMenu` leaks/overflows stack memory on `main`.

## Proposed Fix & Ripple Surface
- Clamp `pPlayerName` and `pLocationName` serialization in `SaveHeader` to `std::min<size_t>(strlen(s), 254)` characters followed by an explicit `'\0'` byte (`cLength = clampedLen + 1 <= 255`), and guard `if (TESObjectCELL* pCell = pPlayer->GetParentCell())` at `6868` matching `GenerateSaveGameFileName:4827`.

- **Audit Unit / Packet:** `AU-1A-1` / `PKT-au1a1b-11` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
