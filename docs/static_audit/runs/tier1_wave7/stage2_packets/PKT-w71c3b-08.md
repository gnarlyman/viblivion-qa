## EVIDENCE_PACKET: PKT-w71c3b-08

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c3b-08`
- **Source Leads:** `L-w7-1c3b-14`
- **Audit Unit / Slice:** `AU-1C-3-2` / `AU-1C-3b` (`origin/main` @ `81c0ecd`)
- **Primary File / Symbol:** `src/Oblivion/AI/PlayerCharacter.cpp:6412-6423` (`PlayerCharacter::LevelUp`), `src/Oblivion/AI/PlayerCharacter.h:1533-1536` (`char iSpecializationCount[3]`)
- **Rule / Invariant Axes / Severity:** `PB-006` | `BUFFER_ARITHMETIC` | **`MEDIUM`**
- **PR Relation:** `NONE`
- **Dedup Check (`G-154..G-183`, `S-1..S-108`):** Distinct from all `G-*` / `S-*`.

### (2) Defect Claim & Violated Invariant
- `PlayerCharacter::iSpecializationCount` has **3** elements (`char iSpecializationCount[3];` at `PlayerCharacter.h:1533`, indices `0..2`: Combat, Magic, Stealth; validated as `iSpecialization >= 0 && iSpecialization < 3` in `AdvanceSkill:8295`, zeroed as 3 bytes in `CalculateSkillAdvancementUses:6828`, serialized as 3 bytes in `SaveGame:2573` / `LoadGame:3249`, and displayed as `[0..2]` in `DisplayDebugText:10491-10497`).
- In `PlayerCharacter::LevelUp` (`PlayerCharacter.cpp:6412-6423`), the decrement loop wraps with **`if (aiSpecial > 3) aiSpecial = 0;`** (off-by-one — should be `>= 3` or `> 2`):
  - On **every single level-up** (`iLevelUpSkillCount` defaults to `10`), `aiSpecial` visits `0, 1, 2, 3, 0, 1, 2, 3, 0, 1`.
  - On iterations `icount = 3` and `icount = 7`, `iSpecializationCount[3]` performs an **out-of-bounds array read** (strict C++ UB) of uninitialized padding byte `pad5BB` (`PlayerCharacter.h:1535`), and an **out-of-bounds write (`--`)** whenever `(SInt8)pad5BB > 0`.
  - **Observable gameplay skew:** 2 of the 10 decrement iterations per level-up are wasted on OOB slot `[3]`, so `[0..2]` only receive `3, 3, 2` decrements instead of `4, 3, 3` (leaving specialization counts inflated and permanently biased toward Stealth in `sdt 10` and `.ess` saves).

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
```cpp
// src/Oblivion/AI/PlayerCharacter.h:1533-1537
    char iSpecializationCount[3];          // 5B8. Name src: OR PDB
public:
    UInt8 pad5BB;                   // 5BB. Name src: inferred
protected:
    SInt32 iNumberTraining;                  // 5BC. Name src: OR PDB

// src/Oblivion/AI/PlayerCharacter.cpp:6412-6423 (PlayerCharacter::LevelUp)
    SInt32 aiSpecial = 0;
    SInt32 icount = 0;
    while (icount < iLevelUpSkillCount.Int())
    {
        if ((SInt8)iSpecializationCount[aiSpecial] > 0)
            iSpecializationCount[aiSpecial]--;
        ++icount;
        ++aiSpecial;
        if (aiSpecial > 3)
            aiSpecial = 0;
    }

// src/Oblivion/AI/PlayerCharacter.cpp:8294-8296 (AdvanceSkill bounds check proves valid range is 0..2)
    SInt32 iSpecialization = apSkill->GetSpecialization();
    if (iSpecialization >= 0 && iSpecialization < 3)
        iSpecializationCount[iSpecialization]++;

// src/Oblivion/AI/PlayerCharacter.cpp:3249 & 10491-10497 (LoadGame & DisplayDebugText confirm 3 elements)
    LoadGameData(iSpecializationCount, 3);
    ...
    sprintf(acLine, "Combat: %d", pPlayer->iSpecializationCount[0]);
    sprintf(acLine, "Magic: %d", pPlayer->iSpecializationCount[1]);
    sprintf(acLine, "Stealth: %d", pPlayer->iSpecializationCount[2]);
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **Honest blast-radius assessment:** On MSVC x64, `PlayerCharacter.h:1535` places 1 byte of explicit struct padding (`UInt8 pad5BB`) between `char iSpecializationCount[3]` and `SInt32 iNumberTraining` (aligned to 4 bytes), so `iSpecializationCount[3]` hits uninitialized `pad5BB` rather than corrupting `iNumberTraining` or faulting under `--guard-heap 1`.
- However, it is a 100% deterministic out-of-bounds array read/write on every level-up (caught by ASan/UBSan and standard C++ UB) AND causes a concrete, directly observable gameplay state bug (wasting 2/10 decrements per level-up, skewing `iSpecializationCount[0..2]` displayed in `sdt 10` and serialized to `.ess`). None of `FP-001..FP-013` apply.

### (5) Minimal Stage-4 Runtime Repro Sketch
- Launch `Oblivion64.exe`, load any save, open console (`~`), run `sdt 10` and `tdt` to display `Specialization Counts` (`Combat`, `Magic`, `Stealth`).
- Advance Stealth major skills 10 times (e.g., `advskill sneak 10` -> `Stealth: 10`), then sleep to trigger `LevelUp`.
- **Oracle:** `Stealth` drops from `10` to `8` (only 2 decrements instead of 3, and total decrements across all 3 specs sum to at most 8 instead of 10 because `aiSpecial == 3` wasted 2 iterations on OOB `pad5BB`). Under ASan/UBSan builds, flags immediate out-of-bounds access on `iSpecializationCount[3]`.
