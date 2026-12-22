# S-179: MiddleHighProcess::Revert omits clearing pCurrentSpell, pCurrentPackageSpell, and pDesiredTarget across persistent-actor save-load reset

| Field | Value |
|---|---|
| **ID** | `S-179` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-001` (`RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`MobileObject::Revert` (`src/Oblivion/AI/MobileObject.cpp:390-401`) preserves `pCurrentProcess` across save-load and world reset for all enabled, non-deleted persistent actors. `MiddleHighProcess::Revert` (`src/Oblivion/AI/MiddleHighProcess.cpp:3108-3156`) clears sibling raw pointers (`pCurrentFurniture`, `pCommandingActor`, `pLastBoundWeapon`, `pCurrentWeaponEffect`, `pSavedAquireObject`), but omits zeroing `pCurrentSpell` (`MagicItem*`), `pCurrentPackageSpell` (`MagicItem*`), and `pDesiredTarget` (`MagicTarget*`). When Session A assigns a `0xFFxxxxxx` crafted/cloned `MagicItem*` or `MagicTarget*` and Session B does not run `MiddleHighProcess::LoadGame` on that actor (unchanged persistent NPC in target save, New Game reset, or `< 0x71` save skipping `pCurrentPackageSpell` at `:2113-2118`), the freed Session-A pointers dangle into `MiddleHighProcess::SaveGame` (`:1929, :1933, :1972`) and AI spell ticks.

## Chronological Witness (`T0..Tk`)
- **T0 (`src/Oblivion/AI/Actor.cpp:2463-2478, 11596, 12828`):** Persistent enabled NPC in `HighProcess`/`MiddleHighProcess` caches a Session-A `0xFFxxxxxx` `MagicItem*` in `pCurrentSpell`/`pCurrentPackageSpell` or `0xFFxxxxxx` `MagicTarget*` in `pDesiredTarget`.
- **T1 (`src/Oblivion/AI/MobileObject.cpp:390-401`):** Loading an earlier clean save (Session B) calls `pCurrentProcess->Revert` without deleting `pCurrentProcess`.
- **T2 (`src/Oblivion/AI/MiddleHighProcess.cpp:3108-3156`):** `MiddleHighProcess::Revert` leaves all three pointers non-null while Session-A `0xFFxxxxxx` forms are freed and unmapped.
- **T3 (`src/Oblivion/AI/MiddleHighProcess.cpp:1929, 1933, 1972`):** `SaveGame` or next AI tick invokes virtual `GetMagicItemFormID()` / `GetMagicTargetFormID()` on freed memory (`0xC0000005` UAF).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Launch `Oblivion64.exe --guard-heap 1`, run `coc TestingHall`, and `save s_revert_clean` before visiting persistent NPC `00023999`.
- `coc WeynonPrioryHouse`, create a `0xFFxxxxxx` spell/potion (Alchemy apparatus, Spellmaking altar, or integrated OBSE `CloneForm`), assign it to `00023999` and trigger combat spell selection, then `load s_revert_clean` followed by `save s_revert_uaf`.
- **Oracle:** Deterministic `0xC0000005` read AV on freed `MagicItem` / `MagicTarget` vtable under `--guard-heap 1`.

## Proposed Fix & Ripple Surface
- Zero `pCurrentSpell = 0;`, `pCurrentPackageSpell = 0;`, and `pDesiredTarget = 0;` inside `MiddleHighProcess::Revert` (`GetRevertBefore()`), and zero `pCurrentPackageSpell = 0;` in `MiddleHighProcess::LoadGame` when `GetCurrentVersion() < 0x71`.
- Audit `HighProcess::Revert`, `MiddleLowProcess::Revert`, and `ProcessLists::ReferDestructorNullOut` (`pPlayer` and `NonActorMagicTarget` coverage).

- **Audit Unit / Packet:** `AU-1C-5-2` / `PKT-w81c5mh-07` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
