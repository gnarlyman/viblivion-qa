### Summary
`PlayerCharacter::SaveGame` (`PlayerCharacter.cpp:2631-2637`) truncates `strlen(pfullname) + 1` into `UInt8 clength` (wrapping to `0` at 255 chars and omitting the NUL byte at `>= 256` chars, breaking `GetSaveSize:2131-2132` symmetry). `PlayerCharacter::LoadGame` (`PlayerCharacter.cpp:3305-3313`) reads `clength` bytes into uninitialized `char pfullname[260]` without NUL-terminating before `base->SetFullName(pfullname)`, leaking uninitialized stack bytes and risking a stack over-read past `pfullname[259]`.

### Classification
- **Domain:** Game Issue — Vanilla byte-matching decompilation discrepancy (Save-Load Buffer & String Serialization)
- **Rule / Axes:** `PB-004` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`)
- **Severity:** `HIGH`

### Standalone Reproduction (`Oblivion64.exe` — Main Menu `coc` with minimal `.esp`)
1. Load a minimal `.esp` setting `NPC_` `0x00000007` (`Player`) `FULL` subrecord to 260 `'A'`s.
2. Launch `Oblivion64.exe`, open console (`~`), and run `coc TestingHall`.
3. Run `save test_pcname` then `load test_pcname` and open the character menu: the player name contains `'AAAAA'` followed by leaked uninitialized stack bytes.

### Fix Direction
Clamp serialized `clength` consistently across `GetSaveSize` and `SaveGame` (e.g. max 254 chars + explicit trailing `'\0'` so `UInt8` length never wraps and stream size matches), zero-init `char pfullname[260] = {}` in `LoadGame`, and force `pfullname[clength ? clength - 1 : 0] = '\0'` (or `pfullname[clength] = '\0'` inside a `char pfullname[256]`+1 buffer) before `SetFullName`.

- **Audit Unit / Packet:** `AU-1C-3-1` / `PKT-w71c3a-06` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **PR Relation:** `NONE`
