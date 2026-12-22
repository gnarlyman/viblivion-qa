# Stage-2 Report — Cluster `effects` (`AU-1C-1c`, `origin/main` @ `81c0ecd`)

## Part 1: Disposition Summary (`stage2_decisions.json`)

```json
{
  "cluster_id": "effects",
  "audit_unit_id": "AU-1C-1c",
  "killed_leads": [
    {
      "lead_id": "AU-1C-1c-L11",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "src/Oblivion/Magic/MagicHitEffect.cpp:24-52 — MagicHitEffect::InstantiateHitEffects only ever constructs MagicModelHitEffect (type 5) and MagicShaderHitEffect (type 6) for ActiveEffect::pHitEffects; ActiveEffect::LoadGame:541-555 default-branch null deref is unreachable on engine-written .ess saves."
    },
    {
      "lead_id": "AU-1C-1c-L15",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-CANDIDATE: ActiveEffect::Dispel(true) only sets bFinished/bDone and calls Finish() without unlinking from ActiveEffectList.",
      "dormant_shunt": false,
      "kill_proof": "src/Oblivion/Magic/ActiveEffect.cpp:691-696,1027-1041 — ActiveEffect::Dispel(true) invokes UpdateEffect(0.0f)->Finish() and sets bDone=1 without removing/freeing nodes in apActiveEffectList; SummonCreatureEffect::Finish (SummonCreatureEffect.cpp:91) dispels SOUL_TRAP on pSummonedCreature, not on apActor."
    }
  ],
  "survived_packets": [
    "PKT-effects-01",
    "PKT-effects-02",
    "PKT-effects-03",
    "PKT-effects-04",
    "PKT-effects-05",
    "PKT-effects-06"
  ],
  "deferred_survivors": [
    {
      "lead_id": "AU-1C-1c-L03",
      "rule_id": "PB-001",
      "severity": "HIGH",
      "pr_relation": "NONE",
      "summary": "SummonCreatureEffect.cpp:62-75 Copy() aliases raw Actor* pSummonedCreature across cloned effects (called by MiddleHighProcess.cpp:1733 & MagicTarget.cpp:635), and Actor::~Actor (Actor.cpp:11068-11083) skips CheckSummonedActor() when GetCurrentAIProcess()==0 or unloading, leaving pSummonedCreature dangling for Finish()/Update()/SaveGame()."
    },
    {
      "lead_id": "AU-1C-1c-L07",
      "rule_id": "PB-004",
      "severity": "MEDIUM-HIGH",
      "pr_relation": "NONE",
      "summary": "ActiveEffect.cpp:1118-1121 computes pSaveLoadGame->m_pBuffer = pCur + (isize - uiRead) where isize is UInt16 and uiRead is UInt32 without checking uiRead <= isize (causing ~4 GB unsigned-underflow OOB jump on UInt16 wrap or mismatched subrecord; note pcount in SaveActiveEffectList is safe because TESSaveLoadGame::SaveGameData:540-546 does not reallocate)."
    },
    {
      "lead_id": "AU-1C-1c-L08",
      "rule_id": "PB-001",
      "severity": "HIGH",
      "pr_relation": "NONE",
      "summary": "ReanimateEffect.cpp:30,91,206,279 stores raw bhkRigidBody* pBody unchecked from pcol->GetWorldObject(), aliases it in Copy(), has zero clears anywhere on target 3D/Havok teardown (Set3D(0)/InitHavok), and divides 1.0f/afSecondsElapsed at line 279 (reachable with 0.0f when fupdateTime==0 at ActiveEffect.cpp:967-971)."
    },
    {
      "lead_id": "AU-1C-1c-L10",
      "rule_id": "PB-012",
      "severity": "HIGH",
      "pr_relation": "NONE",
      "summary": "BoundItemEffect.cpp:642-710 null-checks pactor at line 650 then unconditionally dereferences pactor at lines 684, 698 (UnEquipObject) and 703 (GetExtra()->GetContainerChanges()) when pTarget fails to resolve on dropped-plugin load; GetAssociatedItem() can also pass nullptr to inventory helpers."
    },
    {
      "lead_id": "AU-1C-1c-L12",
      "rule_id": "PB-012",
      "severity": "MEDIUM",
      "pr_relation": "NONE",
      "summary": "ScriptEffect.cpp:115-118 calls pScript->CloneLocals() without checking if (pScript) when isize!=0 on load (unlike Start/Finish/Update at lines 42,54,70 which all guard pScript), crashing if a mod update strips the script from a SEFF EffectItem."
    },
    {
      "lead_id": "AU-1C-1c-L13",
      "rule_id": "PB-012",
      "severity": "MEDIUM",
      "pr_relation": "NONE",
      "summary": "MagicShaderHitEffect.cpp:414-424 null-checks pParticles (spTexEffectData) at line 415 then unconditionally dereferences pParticles->FillColor.a and spTexEffectData->RimColor.a at lines 422-423 when bWeaponEnchantment is true; reachable via Actor.cpp:15103 for particle-only weapon shaders (DISABLE_TEXTURE_SHADER)."
    },
    {
      "lead_id": "AU-1C-1c-L14",
      "rule_id": "PB-012",
      "severity": "MEDIUM",
      "pr_relation": "NONE",
      "summary": "AbsorbEffect.cpp:217-235 dereferences pTargetRef->GetParentCell()->QuadNodeChild(...), pparentNode->AttachChild(...), and panim->GetControllerManager()->GetObjectPalette()->GetAVObject(...) without null checks during Start()/FinishInitLoadGame()."
    }
  ]
}
```

## Part 2: Evidence Packets (`PKT-effects-01..06`)

*(Saved verbatim from Stage-2 Neon subagent `37c72aae-9201-4c08-874a-5c9707ecb063`.)*

### PKT-effects-01
- `ActiveEffect::InitLoadGame` (`src/Oblivion/Magic/ActiveEffect.cpp:583-595`), `PB-003`, `pr_relation: NONE`.
- `if (itargetID)` gates `pSource = dynamic_cast<TESBoundObject*>(TESForm::GetFormByNumericID((UInt32)(uintptr_t)savedForm))` instead of `if (savedForm)`.

### PKT-effects-02
- `ActiveEffect::pCaster` scrub gap (`src/Oblivion/AI/ProcessLists.cpp:3553-3573`, `MobileObject.cpp:990-1046`, `NonActorMagicCaster.cpp:89-109`), `PB-001`, `pr_relation: OVERLAPS_OPEN_PR(#43)_STILL_PRESENT`.

### PKT-effects-03
- `TelekinesisEffect::Update` (`src/Oblivion/Magic/TelekinesisEffect.cpp:205-227`), `PB-012`, `pr_relation: NONE`.
- `grabSpring->GethkRigidBody()` dereferenced 14 lines before `if (!grabSpring || ...)`.

### PKT-effects-04
- `TelekinesisEffect::pRef` (`src/Oblivion/Magic/TelekinesisEffect.h:71`, `.cpp:126-180`), `PB-001`, `pr_relation: NONE`.

### PKT-effects-05
- `MagicModelHitEffect::LoadGame / ~MagicModelHitEffect` (`src/Oblivion/Magic/MagicModelHitEffect.cpp:121-186`), `PB-003`, `pr_relation: NONE`.

### PKT-effects-06
- `MagicShaderHitEffect::~MagicShaderHitEffect / Init` (`src/Oblivion/Magic/MagicShaderHitEffect.cpp:202-211,288-289,341-342`), `PB-004`, `pr_relation: NONE`.
