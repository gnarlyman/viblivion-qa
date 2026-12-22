# S-8: MagicFogProjectile::pTargetList raw TESObjectREFR* never scrubbed on deletion (UAF in SaveGame)

| Field | Value |
| --- | --- |
| **ID** | `S-8` |
| **Domain** | Game Issue (`viblivion`) / AI & Save Lifetime (Vanilla defect) |
| **Rule / Severity** | `PB-001` / **`HIGH`** |
| **Audit Unit / Packet** | `AU-1C-1a` / `PKT-projectiles-03` (`origin/main` @ `81c0ecd`) |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed (`NONE`); queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof

- **Locations:** `src/Oblivion/Magic/MagicFogProjectile.cpp:115-130, 154-169`
- CheckAddTarget stores raw unowned TESObjectREFR* in pTargetList with zero teardown scrubs in Actor::~Actor, TESObjectREFR::~TESObjectREFR, CleanUpOtherMobileObjects, or ReferDestructorNullOut. Deleting a struck summon/actor while the fog cloud persists leaves SaveGame:161 calling GetFormID() on freed heap memory.

## Chronological Witness (`T0..Tk`)

- T0: Cast persistent fog spell hitting a summoned creature.
- T1: Dispel or replace/expire the summon while the fog cloud remains active so the Actor is freed.
- T2: Save the game before the fog expires.
- T3: MagicFogProjectile::SaveGame:161 reads plist->pTarget->GetFormID() on freed memory -> 0xC0000005 under --guard-heap 1.

## Stage-4 Runtime Proof Plan (Zero Game Code Edits)

Launch Oblivion64.exe --guard-heap 1; cast summon, hit with lingering fog spell, dispel/replace summon, run `save` -> 0xC0000005 in MagicFogProjectile::SaveGame.

## Proposed Fix Direction & Ripple Surface

- **Fix:** Store FormID in SpellTarget (resolving via GetFormByNumericID) or scrub pTargetList on TESObjectREFR teardown.
- `HORIZONTAL_SIBLING` `src/Oblivion/Magic/MagicFogProjectile.cpp:164` — Also check SpellTarget::pEffect lifetime if dynamic/created MagicItem is deleted.
