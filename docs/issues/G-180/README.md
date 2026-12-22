# G-180: `TESObjectCELL::GetSaveSize` vs `SaveGame` `CHANGE_CELL_FULLNAME` `UInt8` Truncation Corrupts `.ess` Record (256-Byte Tail)

| Field | Value |
| --- | --- |
| **ID** | `G-180` (promoted from [`S-101`](../S-101/README.md)) |
| **Domain** | Game Issue (`viblivion`) / Save Corruption (`PB-003`) |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Runtime-confirmed binary `.ess` corruption on `origin/main` @ `81c0ecd` (Build `#355`)** |
| **Root Cause** | `src/TESShared/TESObjectCELL.cpp:1754-1758, 1785-1792` (`GetSaveSize` vs `SaveGame`) |

## Evidence

- **Run:** `vib_run_13850` (Build `#355` `static-audit-81c0ecd`, `--guard-heap 1`, `frames_run=600`, `exit_code=0`, saved `E:\ViblivionQA\sandboxes\vib_run_13850\Saves\s101_cell_fullname.ess`, `977,814` bytes)
- **Binary `.ess` Proof (`TestingHall` `CELL` `000231AD`, type `0x30` at offset `613975`):**
  - `changeFlags = 0x10000010`, `version = 125`, `dataSize = 331`
  - `SeenData` = `70` bytes
  - `CHANGE_CELL_FULLNAME` payload written = `b'\x04AAAA'` (`5` bytes instead of `1 + 260 = 261` bytes — `UInt8 clength = 260 mod 256 = 4`)
  - Trailing unconsumed slab tail inside the record = **`256` zeroed bytes** (`70 + 1 + 4 + 256 = 331`; next valid change record `0007587B` starts at offset `614318`)
- **Analysis:** `SetCellFullName` accepts up to `511` bytes (`char pMessage[0x200]`), `TESObjectCELL::GetSaveSize` reserves `1 + strlen` (`261` bytes), and `TESObjectCELL::SaveGame` truncates `UInt8 clength = strlen` (`4`), writing `256` bytes of uninitialized/slab tail into `.ess` (and note the paired `pCellGrid == nullptr` dereference in `TESObjectCELL::GetSaveSize:1762` tracked in `S-101`).

## Standalone Reproduction (`Oblivion64.exe` only, any save or new game)

1. Launch `Oblivion64.exe` and load any save (or start a new game).
2. Open the console (`` ` ``) and execute:
   ```
   coc TestingHall
   SetCellFullName TestingHall "<260 'A' characters>"
   save s101_cell_fullname
   ```
3. Inspect the `TestingHall` `CELL` (`000231AD`, type `0x30`) change record inside `Saves\s101_cell_fullname.ess`.
4. **Actual result:** `dataSize` is `331` (`70 + 261`), the stored cell name is truncated to `b'\x04AAAA'` (`5` bytes), and `256` trailing slab bytes fill the remainder of the record.

## Proposed Fix

Clamp serialized `CHANGE_CELL_FULLNAME` length identically in both `TESObjectCELL::GetSaveSize` and `TESObjectCELL::SaveGame` (`std::min<size_t>(strlen(pfullname), 0xFF)`), and guard `pCellGrid` in `GetSaveSize:1762` / `SaveGame:1802`.
