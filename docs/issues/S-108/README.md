# S-108: `ProcessLists::ReferDestructorNullOut` & `~TESObjectREFR` Miss `ExtraPackage::pTarg` and `ExtraFollower::pActorlist` Scrubbing (`SaveGame` UAF)

| Field | Value |
|---|---|
| **ID** | `S-108` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-002`, `PB-001` (`TEARDOWN_ORDER`, `RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `OVERLAPS_OPEN_PR(fork#41)_STILL_PRESENT` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`ProcessLists::ReferDestructorNullOut(TESObjectREFR* apActor)` (`src/Oblivion/AI/ProcessLists.cpp:3492-3629`) fails to scrub `ExtraPackage::pTarg` and `ExtraFollower::pActorlist` across three gaps:
1. **Unlinked / `!pproc` actors skipped:** `ReferDestructorNullOut` only walks process lists `0..4` and executes `if (!pproc) continue;` (`:3541, :3547`) *before* scrubbing `ExtraPackage::pTarg` (`:3578-3580`) and `ExtraFollower::pActorlist` (`:3599`), skipping every disabled, unloaded-processless, or already-unlinked actor.
2. **`pPlayer` `ExtraPackage::pTarg` omitted:** The `pPlayer` scrub block (`:3494-3507`) never clears `pPlayer`'s `EXTRA_PACKAGE` (written at `PlayerCharacter.cpp:1683`) and is skipped completely when `!apActor->IsActor()`.
3. **`~TESObjectREFR` `GetTargeted()` gate:** `TESObjectREFR::~TESObjectREFR` (`src/TESShared/TESObjectREFR.cpp:3240`) only calls `ReferDestructorNullOut(this)` if `GetTargeted()` is set.
On `.ess` save, `ExtraDataList::SaveGame` (`src/TESShared/ExtraDataList.cpp:881, 974`) dereferences freed `ppackage->pTarg->GetFormID()` and `((TESForm*)pactor)->GetFormID()`.

## Chronological Witness (`T0..T4`)
- **T0** (`src/TESShared/Package.cpp:1372`, `src/Oblivion/AI/LowProcess.cpp:1855-1857`, `src/Oblivion/PlayerCharacter.cpp:1683`): Persistent actor `L` (or `pPlayer`) stores dynamic `0xFFxxxxxx` actor/ref `F` in `ExtraFollower::pActorlist` or `ExtraPackage::pTarg`.
- **T1**: `L` is disabled (`L.disable`) or unlinked from `ProcessLists` / loses `pCurrentProcess` while `L->m_Extra` persists.
- **T2** (`src/Oblivion/AI/Actor.cpp:11069`, `src/TESShared/TESObjectREFR.cpp:3240`): `F` expires or is deleted by `pcb` / `UnLoadAllTempData`.
- **T3** (`src/Oblivion/AI/ProcessLists.cpp:3494-3507, 3541, 3547`): `ReferDestructorNullOut(F)` misses `L` / `pPlayer`.
- **T4** (`src/TESShared/ExtraDataList.cpp:881, 974`): `save` dereferences freed `F` (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Flags / Fixture:** `--guard-heap 1` + minimal `.esp` (or vanilla follower setup) attaching `0xFFxxxxxx` follower `F` to persistent NPC `L`.
- **Steps:** Confirm `F` follows `L`, run `<L>.disable`, destroy `F` (summon expiry or kill + `coc TestingHall` + `pcb`), and execute `save s_follower_scrub_uaf`.
- **Oracle:** Confirm `0xC0000005` AV at `ExtraDataList.cpp:974` / `:881`; falsified if `ReferDestructorNullOut` or `disable` clears all stale pointers and `save` + `savescan` pass cleanly.

## Proposed Fix & Ripple Surface
- Move `ExtraPackage::pTarg` and `ExtraFollower` scrubs above `if (!pproc) continue;` in `ReferDestructorNullOut`, scrub `pPlayer`'s `EXTRA_PACKAGE` unconditionally (for both actor and non-actor `apActor`), ensure every `ExtraPackage::pTarg` writer calls `SetTargeted(true)` on non-actor targets, and scrub or register processless/unlinked holders (alongside sibling `ProcessLists::NullOutActorsPackage` at `ProcessLists.cpp:800-855`).

- **Audit Unit / Packet:** `AU-1C-1d` / `PKT-au1c1d-05` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
