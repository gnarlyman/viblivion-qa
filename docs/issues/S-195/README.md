# S-195: ProcessLists::NullOutActorInCrimeList and NullOutReferenceInCrimeList skip remaining crimes on delete, leaving dangling Actor/Ref pointers in GlobalCrimeListArray

| Field | Value |
|---|---|
| **ID** | `S-195` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-001` (`RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`, `SAVELOAD_SYMMETRY`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`Crime` objects in `g_processManager.GlobalCrimeListArray[0..5]` store raw non-refcounted pointers (`pcrimetarget`, `pcriminal`, `pObjectStolen`, `pOwnership`, and `pActorsknowofCrime`). Two loop-restart defects leave freed pointers live after `~Actor` / `~TESObjectREFR`:
1. `ProcessLists::NullOutActorInCrimeList` (`src/Oblivion/AI/ProcessLists.cpp:1215-1247`): the active v1.2 `#else` branch executes `i = 0; break;` after deleting a matching crime; when `i == 0` (`CRIME_TYPE_STEAL`), the outer `for (SInt32 i = 0; i < 6; i++)` increments `i` to `1`, skipping all remaining bucket-0 thefts and witness removals.
2. `ProcessLists::NullOutReferenceInCrimeList` (`src/Oblivion/AI/ProcessLists.cpp:1949-1966`): ignores `pcriminal`/`pActorsknowofCrime`, and after deleting a head crime (`BSSimpleList::Remove` shifts the next item into `plist`), sets `pHead = plist;` whereupon the `for` post-statement executes `pHead = pHead->m_pkNext`, skipping the shifted head crime across all buckets `0..5`.
3. Neither scrubber nor `TESForm::~TESForm` clears `Crime::pObjectStolen` or `Crime::pOwnership` when dynamic `0xFFxxxxxx` forms are deleted.

## Chronological Witness (`T0..T4`)
- **T0 (`src/Oblivion/AI/Character.cpp:1417-1421`):** Two `CRIME_TYPE_STEAL` records `C1` (witnessed by `0xFFxxxxxx` Actor `A`) and `C2` (targeting `A`) are added to `GlobalCrimeListArray[0]`.
- **T1 (`src/Oblivion/AI/Actor.cpp:11071`):** `A` is destroyed during gameplay (`!GetClearingData()`), calling `NullOutActorInCrimeList(A)`.
- **T2 (`src/Oblivion/AI/ProcessLists.cpp:1236`):** Deleting `C2` at `i == 0` runs `i = 0; break;`, advancing `i` to `1` and leaving `A` in `C1->pActorsknowofCrime`.
- **T3 (`src/Oblivion/AI/ProcessLists.cpp:1954-1962`):** `NullOutReferenceInCrimeList(A)` does not inspect `pActorsknowofCrime` (and skips shifted head entries on `pcrimetarget` matches).
- **T4 (`src/Oblivion/AI/AlarmPackage.cpp:345-366`):** `Crime::SaveGame()` calls `GetFormID()` on freed `A` -> immediate `0xC0000005` UAF under `--guard-heap 1`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Launch `Oblivion64.exe --guard-heap 1`, clone a nearby NPC via `CreateFullActorCopy` (`A`), commit a theft witnessed by `A` (`C1`), and commit a second theft/pickpocket against `A` (`C2`).
2. Run `<ARefID>.DeleteFullActorCopy`, then run `save crime_uaf`.
- **Confirming Oracle:** Immediate `0xC0000005` access violation in `Crime::SaveGame` (`AlarmPackage.cpp:345-366`).
- **Falsifying Oracle:** `save crime_uaf` succeeds under `--guard-heap 1` with zero stale pointers in `GlobalCrimeListArray`.

## Proposed Fix & Ripple Surface
- In `NullOutActorInCrimeList`, rescan the current bucket (`i = -1; break;` or `while` cursor reset without post-increment skip) so bucket `0` is fully scrubbed.
- In `NullOutReferenceInCrimeList`, replace the `for (...; pHead = pHead->m_pkNext)` loop with an explicit `while` loop that only advances `pHead = pHead->m_pkNext` when the current head was not removed, and scrub `pObjectStolen` / `pOwnership` on dynamic form teardown.

- **Audit Unit / Packet:** `AU-1C-5-3` / `PKT-w81c6b-01` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **Cross-Reference:** Consolidated with `PKT-w81c5pl-03` (`ProcessLists::NullOutActorInCrimeList` `i = 0; break;` + `NullOutReferenceInCrimeList` shifted-head skip + unscrubbed `Crime::pObjectStolen`/`pOwnership`).
