# S-10: MagicProjectile::CheckShotBehindWall omits !pref check before pref->IsActor()

| Field | Value |
| --- | --- |
| **ID** | `S-10` |
| **Domain** | Game Issue (`viblivion`) / AI & Combat Null-Safety (Vanilla defect) |
| **Rule / Severity** | `PB-012` / **`HIGH`** |
| **Audit Unit / Packet** | `AU-1C-1a` / `PKT-projectiles-05` (`origin/main` @ `81c0ecd`) |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed (`NONE`); queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof

- **Locations:** `src/Oblivion/Magic/MagicProjectile.cpp:414-422`
- CheckShotBehindWall calls TESObjectREFR::FindReferenceFor3D(pav) (returns nullptr for TESObjectLAND/untagged geometry) and evaluates pref->IsActor() without checking `if (!pref)`, unlike ArrowProjectile.cpp:791.

## Chronological Witness (`T0..Tk`)

- T0: Stand flush against steep exterior TESObjectLAND terrain bank/cliff.
- T1: Cast any Target spell aimed into terrain.
- T2: GetAVObjectForCollidable != nullptr, pbody != nullptr, FindReferenceFor3D == nullptr.
- T3: MagicProjectile.cpp:420 calls pref->IsActor() on nullptr -> 0xC0000005.

## Stage-4 Runtime Proof Plan (Zero Game Code Edits)

Standard Oblivion64.exe: coc exterior steep cliff, press camera into terrain, cast Target spell -> 0xC0000005 (verify whether TESObjectLAND returns non-null pav).

## Proposed Fix Direction & Ripple Surface

- **Fix:** Guard line 420: `if ((pref && (pref == pPlayer || pref == this || pref->IsActor())) || !pbody) continue;`.
- `HORIZONTAL_SIBLING` `src/Oblivion/AI/ArrowProjectile.cpp:791` — Reference implementation already checks `!pref`.
