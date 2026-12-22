## EVIDENCE_PACKET: PKT-w71c3a-03

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c3a-03`
- **Source Lead(s):** `L-w7-1c3a-03`
- **Rule / Axes / Severity:** `PB-004` | `BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY` | `CRITICAL`
- **Target Symbol & Exact `81c0ecd` Lines:** `PlayerCharacter::LoadGame` (`src/Oblivion/AI/PlayerCharacter.cpp:3081-3090`, ctor `:4431-4437`, `Revert:1819-1829`; `src/TESShared/TESSaveLoadGame.cpp:452-460`)
- **Line Shifts vs Stage-1:** `3081-3090` (Stage-1 `3072-3081`).
- **Open PR / Dedup Status:** `NONE`.

### (2) Defect Claim & Violated Invariant
`PlayerCharacter::pchargenskilluses` is always pre-allocated to exactly `21` floats (`0x15 * 4 = 84` bytes) in `PlayerCharacter::PlayerCharacter()` (`:4431`) and reallocated to `0x15` floats in `PlayerCharacter::Revert()` (`:1822`). When `PlayerCharacter::LoadGame` (`:3081-3090`) deserializes save version `>= 0x63`, it reads an unchecked 1-byte `UInt8 ccount` from the `.ess` stream and—because `pchargenskilluses` is already non-null—calls `LoadGameData(pchargenskilluses, ccount * 4)` (`TESSaveLoadGame::LoadGameData` performs raw `memcpy(apData, m_pBuffer, aiSize)` with no upper bound). Any save with `ccount > 21` (up to `255`) writes up to `1,020` bytes into an `84`-byte `FormHeap` buffer, overflowing the heap by up to **936 bytes**.

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\` @ `81c0ecd`)
```cpp
// src/Oblivion/AI/PlayerCharacter.cpp:4431-4437 (PlayerCharacter::PlayerCharacter)
    pchargenskilluses = new float[0x15];
    SInt32 i = 0;
    do
    {
        pchargenskilluses[i] = 0.0f;
        i++;
    } while (i < 0x15);

// src/Oblivion/AI/PlayerCharacter.cpp:1819-1829 (PlayerCharacter::Revert)
    if (data)
    {
        delete[] data;
        pchargenskilluses = 0;
        pchargenskilluses = new float[0x15];
        SInt32 i = 0;
        do
        {
            pchargenskilluses[i] = 0.0f;
            i++;
        } while (i < 0x15);
    }

// src/Oblivion/AI/PlayerCharacter.cpp:3081-3090 (PlayerCharacter::LoadGame)
    if (pSaveLoadGame->GetCurrentVersion() >= 0x63)
    {
        UInt8 ccount;
        LoadGameData(&ccount, 1);
        if (ccount)
        {
            if (!pchargenskilluses)
                pchargenskilluses = new float[ccount];
            LoadGameData(pchargenskilluses, ccount * 4);
        }
    }

// src/TESShared/TESSaveLoadGame.cpp:452-460 (TESSaveLoadGame::LoadGameData)
void TESSaveLoadGame::LoadGameData(void* apData, UInt32 aiSize)
{
    memcpy(apData, m_pBuffer, aiSize);
#ifdef XENON
    NiEndian::Swap32((char*)apData, aiSize / 4);
#endif
    AdvanceBuffer(aiSize);
}
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- None of `FP-001..FP-013` apply. `pchargenskilluses` is never freed to null except in `~PlayerCharacter`; `Revert` immediately reallocates `new float[0x15]`. Neither `TESSaveLoadGame::LoadGame` nor `LoadGameData` validates `ccount <= 0x15` or checks `aiSize` against remaining slab bytes.

### (5) Minimal Stage-4 Runtime Repro Sketch
1. Save a normal game (`save base_chargen`), locate the `PlayerCharacter` (`FormID 0x00000014`) change record in `base_chargen.ess`, patch the `UInt8 ccount` byte (normally `0x15`) at the `pchargenskilluses` offset to `0xFF` (optionally extending the change record size/padding by `936` bytes so `m_pBuffer` read stays in-bounds).
2. Load the patched `.ess` in `Oblivion64.exe --guard-heap 1` via `load base_chargen_patched`.
3. **Expected failure:** Immediate `0xC0000005` heap write AV inside `memcpy` called from `TESSaveLoadGame::LoadGameData` <- `PlayerCharacter::LoadGame:3088` writing past the 84-byte `pchargenskilluses` page.

---
