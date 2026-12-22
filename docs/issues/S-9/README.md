# S-9: ArrowProjectile::CollisionInfo::{pCollidee,pClosestObject} teardown gaps cause UAF

| Field | Value |
| --- | --- |
| **ID** | `S-9` |
| **Domain** | Game Issue (`viblivion`) / Havok & Save Lifetime (Vanilla defect) |
| **Rule / Severity** | `PB-001` / **`HIGH`** |
| **Audit Unit / Packet** | `AU-1C-1a` / `PKT-projectiles-04` (`origin/main` @ `81c0ecd`) |
| **PR Relation** | `OVERLAPS_OPEN_PR(#43)_STILL_PRESENT` |
| **Status** | **OPEN — Stage-3 static proof confirmed (`OVERLAPS_OPEN_PR(#43)_STILL_PRESENT`); queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof

- **Locations:** `src/Oblivion/AI/ArrowProjectile.cpp:313-318,626,869,998-1006,1229,1469-1475; src/TESShared/TESObjectREFR.cpp:3627-3632`
- FinishInitLoadGame:998-1006 omits ClearAttachedRef() when ref is Disabled+Deleted; DeleteAttachedArrows:313-318 skips MIDDLE_HIGH for HIGH actors (and vice versa) and never clears pClosestObject; Set3D(0):3627-3632 skips DeleteAttachedArrows when cell GetState()==1; ~TESObjectREFR never calls DeleteAttachedArrows. Fork PR #43 covers pShooter only.

## Chronological Witness (`T0..Tk`)

- T0: Arrow sticks into a temp/created ref R (sets raw pCollidee and pClosestObject).
- T1a: R is disabled+deleted and saved/reloaded -> FinishInitLoadGame:998-1006 omits ClearAttachedRef().
- T1b: Cell unloads (GetState()==1) -> Set3D(0) skips DeleteAttachedArrows -> UnLoadAllTempData frees R.
- T2: Surviving/destroyed arrow derefs freed pCollidee in SaveGame/Update/ChangeProcessLevel/~ArrowProjectile -> 0xC0000005 under --guard-heap 1.

## Stage-4 Runtime Proof Plan (Zero Game Code Edits)

Launch Oblivion64.exe --guard-heap 1; shoot arrow into non-actor/temp target, trigger disable+markfordelete+reload or cell unload+pcb, save/tick -> 0xC0000005.

## Proposed Fix Direction & Ripple Surface

- **Fix:** Call ClearAttachedRef() in FinishInitLoadGame:998-1006; scan both HIGH and MIDDLE_HIGH in DeleteAttachedArrows and clear pClosestObject; clear arrow attachments on ref unload/dtor.
- `SINK_CALLSITE_SIBLING` `src/Oblivion/AI/MiddleHighProcess.cpp:5431` — Check whether all attached-arrow teardown paths clear pClosestObject too.
