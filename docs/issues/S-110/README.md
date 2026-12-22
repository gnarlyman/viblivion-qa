# S-110: TES::DeadCount dangling TESActorBase* UAF on SaveGame after DeleteFullActorCopy and UInt16 TES::GetSaveSize overflow

| Field | Value |
| :--- | :--- |
| **Status** | OPEN (Static Audit Candidate — awaiting runtime proof) |
| **Rule / Severity** | `PB-001` / `CRITICAL` |
| **PR Relation** | `NONE` |
| **Primary Location** | `src/TESShared/TES.cpp:569-609` (`TES::GetSaveSize`, `TES::SaveGame`), `src/TESShared/TES.cpp:2496-2514` (`TES::AddDeadCount`) |

## Summary
1. **Use-After-Free on Save:** `Actor::Kill` records raw `TESActorBase*` pointers in `TES::DeadCount` via `TES::AddDeadCount()`. `DeleteFullActorCopy` deletes the cloned `0xFFxxxxxx` `TESActorBase` (`delete pBase`) without scrubbing `TES::DeadCount` (neither `DeleteFullActorCopy` nor `~TESActorBase`/`~TESForm` removes entries). The next save dereferences `((TESForm*)pdeadCount->pActorBase)->GetFormID()` (`TES.cpp:601`) on freed memory.
2. **Save Buffer Integer Wrap:** `TES::GetSaveSize()` accumulates `14 + DeadCount.ItemsInList() * 6` in `UInt16 isize`, wrapping at `10,921` entries (`65,540 -> 4`) and causing `TES::SaveGame()` to write `65,540` bytes past a `4`-byte `CreateBuffer(isize)` allocation.

## Witness
1. **T0:** Console/script runs `player.CreateFullActorCopy`, allocating a cloned `TESNPC` (`pBase`, `0xFFxxxxxx`).
2. **T1:** Clone is killed; `Actor::Kill` calls `tes->AddDeadCount(pBase, 1)`.
3. **T2:** Clone is deleted via `DeleteFullActorCopy`, executing `delete pBase` while leaving `DeadCountObject::pActorBase == pBase` in `tes->DeadCount`.
4. **T3:** Next `save` runs `TES::SaveGame()` and faults reading `pBase->GetFormID()` at `TES.cpp:601`.

## Runtime Proof Plan
Launch `Oblivion64.exe` with page heap / `--guard-heap 1` (no `.esp` required). From any game session, execute console commands: `player.CreateFullActorCopy`, select the clone, `kill`, `DeleteFullActorCopy`, `save deadcount_uaf`. Confirm crash at `TES.cpp:601`.

- **Audit Unit / Packet:** `AU-1B-4-1` / `PKT-w71b41-02` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
