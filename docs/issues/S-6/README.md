# S-6: MagicProjectile::pCaster nulled with deferred SetDelete(true) -> null deref in SaveGame/Update/Collide

| Field | Value |
| --- | --- |
| **ID** | `S-6` |
| **Domain** | Game Issue (`viblivion`) / AI & Save Lifetime (Vanilla defect) |
| **Rule / Severity** | `PB-001` / **`HIGH`** |
| **Audit Unit / Packet** | `AU-1C-1a` / `PKT-projectiles-01` (`origin/main` @ `81c0ecd`) |
| **PR Relation** | `OVERLAPS_OPEN_PR(#43)_STILL_PRESENT` |
| **Status** | **OPEN — Stage-3 static proof confirmed (`OVERLAPS_OPEN_PR(#43)_STILL_PRESENT`); queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof

- **Locations:** `src/Oblivion/Magic/MagicProjectile.cpp:139-145,173-182; src/TESShared/TESSaveLoadGame.cpp:1004-1029; src/Oblivion/Magic/MagicFogProjectile.cpp:336-339,383`
- CheckDeletedCaster sets pCaster = 0 and SetDelete(true) without removing the projectile from m_pChanges or ProcessLists before deferred GC. TESSaveLoadGame::SaveGame does not check GetDelete(), MagicFogProjectile::Update only checks GetDelete() in FOG_STATE_SHOOTING (not FOG_STATE_PERSISTANT), and MagicBall/MagicBolt/MagicFog::Collide call GetCaster()->FindTargets(...) unconditionally. (Stage-3 precision note: Actor::~Actor's !GetTemporary() guard checks FORM_Temporary 0x4000, not ordinary 0xFFxxxxxx cell-temp actors; the primary proven bug is the post-CheckDeletedCaster null-pCaster window.)

## Chronological Witness (`T0..Tk`)

- T0: Non-actor trap or actor caster fires a persistent fog / slow magic projectile.
- T1: Caster is destroyed -> CheckDeletedCaster sets pCaster = 0; SetDelete(true); (projectile still queued in m_pChanges / ProcessLists).
- T2: Before deferred GC runs, SaveGame, FOG_STATE_PERSISTANT Update, or Collide executes.
- T3: Unconditional pCaster->GetMagicCasterFormID() / FindTargets(...) -> 0xC0000005 null deref.

## Stage-4 Runtime Proof Plan (Zero Game Code Edits)

Standard Oblivion64.exe (plus --guard-heap 1 to also cover any 0x4000 caster): trap/NPC fires persistent fog or slow projectile, delete caster before GC, tick/collide/save -> 0xC0000005.

## Proposed Fix Direction & Ripple Surface

- **Fix:** Null-guard pCaster (and pSpell) in MagicProjectile::SaveGame; guard FOG_STATE_PERSISTANT Update and MagicBall/Bolt/Fog::Collide with `if (GetDelete() || !GetCaster()) return;`.
- `HORIZONTAL_SIBLING` `src/Oblivion/Magic/MagicBallProjectile.cpp:571` — Unchecked GetCaster()->FindTargets() in Collide.
- `HORIZONTAL_SIBLING` `src/Oblivion/Magic/MagicBoltProjectile.cpp:586` — Unchecked GetCaster()->FindTargets() in Collide.
- `HORIZONTAL_SIBLING` `src/Oblivion/Magic/MagicFogProjectile.cpp:96` — Unchecked GetCaster()->FindTargets() in Collide.
