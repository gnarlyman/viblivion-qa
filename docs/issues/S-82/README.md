# S-82: `TESDataHandler::GetNextIDUnlocked` Unbounded Deadlock Spin Under `0xFFxxxxxx` Dynamic FormID Exhaustion

| Field | Value |
|---|---|
| **ID** | `S-82` |
| **Domain** | Game Issue (`viblivion`) / `64-bit / x64` |
| **Rule / Axes** | `PB-006` (`MOD_LIMITS`) |
| **Severity** | `MEDIUM` |
| **PR Relation** | `COVERED_BY_OPEN_PR(#71)` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
In `#ifdef VIBLIVION` `TESDataHandler::GetNextIDUnlocked` (`src/TESShared/TESDataHandler.cpp:1606-1627`), the dynamic `0xFF000800..0xFFFFFFFF` ID allocator spins in an unbounded `for (;;)` / `while (TESForm::allForms.GetAt(AdvanceCreatedRefIDInline(iNextID), form) || pSaveLoadGame->IsFormIDInChangesMap(iNextID));` loop while callers (`TESDataHandler::GetNextID` at `:1632` and `TESForm::TESForm` at `src/TESShared/TESForm.cpp:1609-1610`) hold `TESForm::ScopedAllFormsLock`. Unlike 32-bit Retail Oblivion (which hit 2 GB VA exhaustion first), 64-bit `Oblivion64.exe` can hold all `16,775,168` dynamic IDs in `m_pChanges` / `allForms` in RAM; exhausting the pool causes an immediate engine-wide deadlock spin. Additionally, `TESDataHandler.cpp:461, 2090` initializes `iNextID = 0x800` without the `0xFF000000` prefix. Both are addressed in open PR `#71`.

## Chronological Witness (`T0..Tk`)
- **T0 (`src/TESShared/TESDataHandler.cpp:1619`):** `0xFF000800..0xFFFFFFFF` is saturated in `allForms` / `m_pChanges` on x64.
- **T1 (`src/TESShared/TESForm.cpp:1609-1610`):** Dynamic form creation acquires `ScopedAllFormsLock` and calls `GetNextIDUnlocked()`.
- **T2 (`src/TESShared/TESDataHandler.cpp:1619`):** `AdvanceCreatedRefIDInline(iNextID)` wraps `0xFFFFFFFF -> 0xFF000800` forever with `ScopedAllFormsLock` held.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Load a synthetic `.ess` fixture enumerating minimal `Changed Forms` entries across `0xFF000800..0xFFFFFFFF` in `Oblivion64.exe` and run console `player.PlaceAtMe 0000000F 1`.
- Confirm unbounded 100% CPU hang inside `GetNextIDUnlocked` on `origin/main` vs bounded exhaustion error with PR `#71`.

## Proposed Fix & Ripple Surface
- Merge PR `#71`'s full-cycle `firstID` sentinel in `GetNextIDUnlocked()` and `0xFF000800u` initialization at `TESDataHandler.cpp:461, 2090`, checking callers at `TESForm.cpp:1610`, `TESSaveLoadGame.cpp:4356`, and `EffectSetting.cpp:209`.

- **Audit Unit / Packet:** `AU-1A-2` / `PKT-au1a2-09` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
