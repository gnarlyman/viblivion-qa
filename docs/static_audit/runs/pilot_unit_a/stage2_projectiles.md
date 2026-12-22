# Stage-2 Report — Cluster `projectiles` (`AU-1C-1a`, `origin/main` @ `81c0ecd`)

## Part 1: Disposition Summary (`stage2_decisions.json`)

```json
{
  "cluster_id": "projectiles",
  "audit_unit_id": "AU-1C-1a",
  "lead_count": 13,
  "killed_leads": [
    {
      "lead_id": "AU-1C-1a-L10",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-001",
      "dormant_shunt": false,
      "kill_proof": "TESShared/TESSaveLoadGame.cpp:1837-1840,7029 — InitForms() unconditionally runs InitLoadGame() (which extracts and zeros MagicBallProjectile::pLight at MagicBallProjectile.cpp:334-335 and MagicFogProjectile::pLight) for every loaded form before PerformDeferredDeletions(), Update(), or SaveGame() can execute; standard two-phase load swizzle."
    },
    {
      "lead_id": "AU-1C-1a-L11",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-CANDIDATE: TESSaveLoadGame pre-allocates a fixed non-reallocating per-form m_pBuffer via CreateBuffer(isize), making cached UInt16* pcount back-patching across SaveGameData/SaveNumericID safe.",
      "dormant_shunt": false,
      "kill_proof": "TESShared/TESSaveLoadGame.cpp:1018-1033,540-546,2053-2065,3966-3982 — CreateBuffer(isize) allocates a fixed contiguous slab; SaveGameData/SaveNumericID only memcpy/store and advance m_pBuffer without reallocation or flush. UInt16 record length is a global .ess format limit and >13k targets on one live fog/bolt is unreachable."
    }
  ],
  "survived_packets": [
    "PKT-projectiles-01",
    "PKT-projectiles-02",
    "PKT-projectiles-03",
    "PKT-projectiles-04",
    "PKT-projectiles-05",
    "PKT-projectiles-06"
  ],
  "deferred_survivors": [
    {
      "lead_id": "AU-1C-1a-L03",
      "rule_id": "PB-003",
      "impact": "UAF_CRASH",
      "pr_relation": "NONE",
      "proof_summary": "MagicBoltProjectile.cpp:189-193,502-519,702 — LoadGame stores BoltSavedData* (0x28 B) in AreaBolt* pAreaBolts (pNext at +0x30 on x64); normal load runs FinishInitLoadGame (TESSaveLoadGame.cpp:7161) before PerformDeferredDeletions (1840), so type-confusion UAF in ~MagicBoltProjectile requires a pre-FinishInitLoadGame abort/delete, while line 702 unconditionally leaks ptempData->pAreaBoltData on every loaded AreaBolt. (LoadNumericID at 191 is safe: TESSaveLoadGame.cpp:3993 loops aiSize>>2.)"
    },
    {
      "lead_id": "AU-1C-1a-L09",
      "rule_id": "PB-003",
      "impact": "STATE_CORRUPTION",
      "pr_relation": "NONE",
      "proof_summary": "ArrowProjectile.cpp:969,1035,884-886 — (icollisionObjectCount << 16) + SInt16(-1) sign-extends -1 and decrements count by 1, causing FinishInitLoadGame count-mismatch warnings and STATE_BOUNCE fallback; pre-0x20 saves store a 64-bit char* in pClosestObject that SaveGame:884 truncates to UInt32 if bNeedsFinishInitLoadGame is still true."
    },
    {
      "lead_id": "AU-1C-1a-L14",
      "rule_id": "PB-012",
      "impact": "NULL_DEREF_CRASH",
      "pr_relation": "NONE",
      "proof_summary": "MagicBoltProjectile.cpp:310-312,370-372,459,582,669,682 — AddAreaTarget explicitly sets pparentNode = 0 in the else branch and immediately calls pparentNode->AttachChild(pnode, true); Update/Collide/FinishInitLoadGame also dereference Get3D() and spBoltProperty without null checks."
    },
    {
      "lead_id": "AU-1C-1a-L15",
      "rule_id": "PB-009",
      "impact": "UAF_CRASH",
      "pr_relation": "NONE",
      "proof_summary": "ArrowProjectile.cpp:2173-2263,2425-2446 — CollideActor calls AttackHandling then dereferences apCollidee/p3d and unchecked parrow3D (line 2249); CollideReference caches raw poldMagic/poldTarget across up to 3 pShooter->ReleaseCast() calls and writes them back unconditionally."
    }
  ]
}
```

## Part 2: Surviving Packet Index (`PKT-projectiles-01..06`)

*(Full verbatim packets recorded from Stage-2 Neon subagent `c0f8ef39-e0d2-4456-b691-fb55645c89cb`.)*

- `PKT-projectiles-01`: `MagicProjectile::pCaster` / `CheckDeletedCaster` / `SaveGame`, `PB-001`, `pr_relation: OVERLAPS_OPEN_PR(#43)_STILL_PRESENT`.
- `PKT-projectiles-02`: `MagicProjectile::InitLoadGame` derefs `pSpell` before `if (!pCaster || !pSpell)`, `PB-012`, `pr_relation: NONE`.
- `PKT-projectiles-03`: `MagicFogProjectile::pTargetList` raw `TESObjectREFR*` never scrubbed, `PB-001`, `pr_relation: NONE`.
- `PKT-projectiles-04`: `ArrowProjectile::CollisionInfo::{pCollidee, pClosestObject}` teardown gaps, `PB-001`, `pr_relation: OVERLAPS_OPEN_PR(#43)_STILL_PRESENT`.
- `PKT-projectiles-05`: `MagicProjectile::CheckShotBehindWall` missing `!pref`, `PB-012`, `pr_relation: NONE`.
- `PKT-projectiles-06`: `MagicProjectile::pDummyObjectRef` not cleared in `TESDataHandler::ClearData()`, `PB-001`, `pr_relation: NONE`.
