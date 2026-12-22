# G-181: `TESSaveLoadGame::SaveHeader` `UInt8` Location-Name Length Wraparound Truncates `.ess` Header Without NUL Terminator

| Field | Value |
| --- | --- |
| **ID** | `G-181` (promoted from [`S-73`](../S-73/README.md)) |
| **Domain** | Game Issue (`viblivion`) / Save Corruption (`PB-004`) |
| **PR Relation** | `OVERLAPS_OPEN_PR(#71)_STILL_PRESENT` |
| **Status** | **OPEN — Runtime-confirmed binary `.ess` header corruption on `origin/main` @ `81c0ecd` (Build `#355`)** |
| **Root Cause** | `src/TESShared/TESSaveLoadGame.cpp` (`SaveHeader` `UInt8` length serialization) |

## Evidence

- **Run:** `vib_run_13850` (Build `#355` `static-audit-81c0ecd`, `--guard-heap 1`, saved `E:\ViblivionQA\sandboxes\vib_run_13850\Saves\s101_cell_fullname.ess`, `977,814` bytes)
- **Binary `.ess` Header Proof (bytes `55..68`):**
  - Raw slice: `b'\x00\x01\x00\x05AAAAA\x18\xe5\xdd?'`
  - `pcLocation` length byte = **`5`** (`(UInt8)(260 + 1) = 5`)
  - `pcLocation` bytes = **`b'AAAAA'`** (5 bytes, **no trailing NUL terminator** — immediately followed by `gameDays` float bytes `\x18\xe5\xdd?`)

## Standalone Reproduction (`Oblivion64.exe` only, any save or new game)

1. Launch `Oblivion64.exe` and load any save (or start a new game).
2. Open the console (`` ` ``) and execute:
   ```
   coc TestingHall
   SetCellFullName TestingHall "<260 'A' characters>"
   save s101_cell_fullname
   ```
3. Inspect the `SaveHeader` `pcLocation` field inside `Saves\s101_cell_fullname.ess`.
4. **Actual result:** `pcLocation` stores length `5` (`261 mod 256`) and 5 raw `'A'` bytes with no NUL terminator.

## Proposed Fix

Clamp `pcName` / `pcLocation` header string lengths to `<= 254` bytes + explicit NUL byte before writing the `UInt8` length prefix in `TESSaveLoadGame::SaveHeader`.
