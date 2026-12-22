## EVIDENCE_PACKET: PKT-w71c3a-06

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c3a-06`
- **Source Lead(s):** `L-w7-1c3a-06` (horizontal sibling of `G-180` `TESObjectCELL` & `G-181` `TESSaveLoadGame::SaveHeader`)
- **Rule / Axes / Severity:** `PB-004` | `BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY` | `HIGH`
- **Target Symbol & Exact `81c0ecd` Lines:** `PlayerCharacter::GetSaveSize` (`:2131-2132`), `PlayerCharacter::SaveGame` (`:2631-2637`), `PlayerCharacter::LoadGame` (`:3305-3313`), `TESFullName::SetFullName` (`src/TESShared/TESFullName.h:43`)
- **Line Shifts vs Stage-1:** `2131-2132, 2631-2637, 3305-3313` (Stage-1 `2123-2124, 2623-2627, 3297-3304`).
- **Open PR / Dedup Status:** `NONE` (distinct from `G-180` and `G-181`).

### (2) Defect Claim & Violated Invariant
`PlayerCharacter::SaveGame` (`:2631-2637`) truncates `strlen(pfullname) + 1` into `UInt8 clength`, and `PlayerCharacter::LoadGame` (`:3305-3313`) reads `clength` bytes into an **uninitialized** stack buffer `char pfullname[260]` without appending a NUL terminator before passing it to `base->SetFullName(pfullname)` (`BSStringT<char>::Set(apName, 0)`, which reads until `\0`).
- **Case 1 (`strlen == 255`):** `UInt8 clength = (UInt8)(255 + 1) = 0`. `SaveGame` writes `0` bytes; `LoadGame` writes `0` bytes into uninitialized `pfullname[260]` and calls `SetFullName(pfullname)` -> **reads arbitrary uninitialized stack bytes** and corrupts the player's name (or reads past stack frame if no NUL in `pfullname[260]`).
- **Case 2 (`strlen >= 256`, e.g., 260 via OBSE `SetName`):** `UInt8 clength` wraps to `5`, writing 5 non-NUL bytes (`"AAAAA"`) with no NUL terminator. `LoadGame` copies 5 non-NUL bytes into uninitialized `pfullname[260]` and `SetFullName(pfullname)` over-reads uninitialized stack bytes past index 5.
- **Case 3 (crafted `.ess` with `clength = 255` non-NUL bytes):** `LoadGame` reads 255 non-NUL bytes into uninitialized `pfullname[260]`; `SetFullName` over-reads uninitialized stack bytes past index 255.

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\` @ `81c0ecd`)
```cpp
// src/Oblivion/AI/PlayerCharacter.cpp:2131-2132 (PlayerCharacter::GetSaveSize)
    const char* pfullname = GetFullName();
    isize += (UInt8)(strlen(pfullname) + 1) + 1;

// src/Oblivion/AI/PlayerCharacter.cpp:2631-2637 (PlayerCharacter::SaveGame)
    {
        const char* pfullname = GetFullName();
        UInt8 clength = strlen(pfullname) + 1;
        SaveGameData(&clength, 1);
        void* it = (void*)pfullname;
        SaveGameData(it, clength);
    }

// src/Oblivion/AI/PlayerCharacter.cpp:3305-3313 (PlayerCharacter::LoadGame)
    {
        UInt8 clength;
        LoadGameData(&clength, 1);
        char pfullname[260];
        LoadGameData(pfullname, clength);
        TESNPC* base = (TESNPC*)GetObjectReference();
        base->SetFullName(pfullname);
    }

// src/TESShared/TESFullName.h:43
    void SetFullName(const char* apName) { this->cFullName.Set(apName, 0); }
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- None of `FP-001..FP-013` apply. Player names >= 255 chars are trivially settable at runtime via integrated native OBSE `SetName` (`src/OBSE/Commands_Inventory.cpp:1827`) or a custom `.esp` overriding `NPC_` `0x00000007` `FULL`.

### (5) Minimal Stage-4 Runtime Repro Sketch
1. Launch `Oblivion64.exe` from any save.
2. Set player base name to 255 (or 260) `'A'` characters via OBSE console (`player.SetName "<255 A's>"` or 260 `'A'`s).
3. Run `save test_pcname`, then `load test_pcname`.
4. **Expected failure:** `test_pcname.ess` stores `clength = 0x00` (or `0x05` + `"AAAAA"` without NUL); on `load`, `LoadGame:3312` reads uninitialized stack bytes from `pfullname[260]` and sets the player's name to corrupted stack garbage.

---
