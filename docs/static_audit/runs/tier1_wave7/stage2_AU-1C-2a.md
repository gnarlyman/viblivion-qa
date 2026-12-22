### DECISIONS_JSON
```json
{
  "slice_id": "AU-1C-2a",
  "audit_unit_id": "AU-1C-2-1",
  "killed_leads": [
    {
      "lead_id": "L-w7-1c2a-01",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-011",
      "dormant_shunt": false,
      "dup_of": null,
      "kill_proof": "TESActorBaseData::GetFactionReaction(TESFaction*, TESActorBase*) (TESActorBaseData.h:158, TESActorBaseData.cpp:440-467) is non-virtual and never accesses `this` (reads only apFaction, apActorBase, pPlayer); on Windows x64 MSVC, calling it with null pNPC (Actor.cpp:1137) passes unused rcx=0 and does not fault (same MSVC null-this non-fault class as FP-011). At Actor.cpp:1113, TESReactionForm::GetReaction(TESForm*) (TESReactionForm.cpp:151) guards `if (apForm)` and all valid TESNPC forms carry a race."
    },
    {
      "lead_id": "L-w7-1c2a-05",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "dup_of": null,
      "kill_proof": "Actor::StartCombat (Actor.cpp:5287) calls Actor::GetBestWeapon(WEAPON_NONE) (Actor.cpp:1848-1875), which calls InventoryChanges::GetBestWeapon(form, fvalue, WEAPON_NONE, /*abUseCanNotWear=*/0) (InventoryChanges.cpp:6843-6995). With abUseCanNotWear=0, both container loops dynamic_cast<TESObjectWEAP*> every candidate (guaranteeing pweap != nullptr at Actor.cpp:5296) and skip bows whenever GetBestAmmo(apActorBase, 0) returns nullptr (InventoryChanges.cpp:6913, 6980). Thus a bow-carrying NPC with 0 arrows cannot have GetBestWeapon return a bow; all StartCombat callers operate on active actors with non-null pCurrentProcess. (Line 5298 only leaks the prior ItemChange*, not a crash/corruption defect; unchecked pchange deref shunted dormant.)"
    },
    {
      "lead_id": "L-w7-1c2a-08",
      "status": "KILLED_STAGE2",
      "reason": "DUP_EXISTING",
      "fp_filter_id": null,
      "dormant_shunt": false,
      "dup_of": "S-59",
      "kill_proof": "Actor::ChangeProcessLevel (Actor.cpp:1774) calls pSaveLoadGame->UnloadForm(this), invoking TESSaveLoadGame::UnloadForm (TESSaveLoadGame.cpp:5874-5900) directly; this is the exact UInt16 GetSaveSize+GetInitialDataSaveSize overflow sink already tracked by S-59 and referenced by RIP-128 (parent_issue: S-59). Dispel() at Actor.cpp:1772 on a non-persistent actor does not delete `this` via Disable()."
    },
    {
      "lead_id": "L-w7-1c2a-10",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "dup_of": null,
      "kill_proof": "In Actor::MovetoHigh (Actor.cpp:5884-5949), `abInCombat && !GetCombatController()` is true only when pCurrentPackage->GetPackType() == 0x0D (PTYPE_COMBAT_LOW, per Actor::IsInCombat :1335 and GetCombatController :1354), which is created solely by LowProcess::EnterCombat (LowProcess.cpp:1597-1615) with an Actor* target. Procedure_Action indexing in MovetoMiddleHigh (:6241) is maintained by CalculateProcedureType/AddToProcedureIndexRunning. The dead `aeCurrentList == 1` branch at Actor.cpp:6290 (unreachable after `:6226` early return on PROCESS_TYPE_MIDDLE_HIGH == 1) causes only a benign bhkBlendCollisionObject::iForceAddCount refcount imbalance (bhkBlendCollisionObject.cpp:384, 638), not a crash, UAF, OOB, or save-integrity bug."
    },
    {
      "lead_id": "L-w7-1c2a-11",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": false,
      "dup_of": null,
      "kill_proof": "Under `#ifdef VIBLIVION` (active on Oblivion64.exe), TESResponse::GetAudioFullPath (TESResponse.cpp:436-490) builds cVoice strictly inside `char ptempPath[260]` (<= 259 bytes), and DialogueResponse::LoadGame (DialogueResponse.cpp:95-100) reads UInt8 cvoiceLength (<= 255 bytes). No other writer to DialogueResponse::cVoice exists, so BSstrcpy(wavFileName, pResponse->GetVoice().m_data) into `char wavFileName[0x200]` (512 bytes) at Actor.cpp:3873 cannot overflow. UI/script callers guarantee non-null apTopic and active pCurrentProcess; UInt16 truncation of sound->GetDuration() (:3890) is benign."
    },
    {
      "lead_id": "L-w7-1c2a-13",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "dup_of": null,
      "kill_proof": "In Actor::AddWornItem (Actor.cpp:5493-5665): (1) line 5498 calls InventoryChanges::GetInventoryChanges(this, GetActorBase(false)) (InventoryChanges.cpp:3137-3146), which allocates and attaches ExtraContainerChanges if missing, guaranteeing m_Extra.GetContainerChanges() != nullptr at :5556; (2) TESBipedModelForm::GetFormAsBipedModel(apObject) (TESBipedModelForm.cpp:220-235) always returns static_cast<TESObjectARMO*>(apObject) (non-null) for ARMO_ID at :5638; (3) every SetCurrentWeapon/Torch/Shield/Ammo call site (Actor.cpp:5935-5938, 6296-6299; MiddleHighProcess.cpp:2968-2971; InventoryChanges.cpp:6099-6180) passes 0, GetWornItem() (InventoryChanges.cpp:4542-4544), or new ItemChange()+AddHead(pTarget), guaranteeing non-null pExtraObjectList at :5589, :5605, :5646, :5653."
    },
    {
      "lead_id": "L-w7-1c2a-14",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": null,
      "dormant_shunt": false,
      "dup_of": null,
      "kill_proof": "ExtraDataList::SetPackageExtra (ExtraDataList.cpp:3170, used by all gameplay, LoadGame :4391, and AddExtraCopy :1391 paths) rejects created packages unless GetPackType() == 1 (`if (apPack->GetIsCreated() && apPack->GetPackType() != 1) return;`). TESPackage::IsInterruptPackage() (Package.cpp:1143-1152) returns true only for types {12..20, 22..24, 27, 28, 30, 32} (never 1 / PTYPE_FOLLOW). Hence a created package cannot simultaneously satisfy ppack->IsInterruptPackage() and reside in m_Extra.GetPackageExtra(), preventing Actor::EndInterruptPackage (Actor.cpp:7967-8008) from deleting the restored pCurrentPackage. pCurrentProcess is guarded non-null at :7956 and not cleared before :8012."
    },
    {
      "lead_id": "L-w7-1c2a-15",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": null,
      "dormant_shunt": false,
      "dup_of": null,
      "kill_proof": "(1) AllSpectatorEvents::IsEventinSpectatorList (SpectatorPackage.cpp:767-800) always returns `new BSSimpleList<SpectatorEvent*>` (never null); (2) CombatController::GetCurrentAllies() (CombatController.h:1040) returns `&CurrentAllies` (embedded member, never null); (3) Actor::GetActorBase(false) (Actor.cpp:669-677) returns non-null `(TESActorBase*)GetObjectReference()` for live actors (already dereferenced at :6406, :6506); (4) peventact at :6555 is returned by group->IsActorInEvent(apAttacker, 0) where apAttacker is non-null, guaranteeing peventact->pActor == apAttacker != nullptr."
    }
  ],
  "survived_packets": [
    "PKT-w71c2a-01",
    "PKT-w71c2a-02",
    "PKT-w71c2a-03",
    "PKT-w71c2a-04",
    "PKT-w71c2a-05",
    "PKT-w71c2a-06",
    "PKT-w71c2a-07"
  ],
  "ripple_checks": [
    {
      "ripple_id": "RIP-128",
      "status": "COVERED_BY_PKT",
      "ref": "S-59 (Actor.cpp:1774 calls TESSaveLoadGame::UnloadForm directly; L-w7-1c2a-08 killed as DUP_EXISTING of S-59; Actor::GetSaveSize UInt16 accumulation also noted in PKT-w71c2a-06)"
    }
  ],
  "new_ripples": [
    {
      "kind": "SINK_CALLSITE_SIBLING",
      "target": "src/Oblivion/AI/HighProcess.cpp:6557,6594,7681,7718; MiddleHighProcess.cpp:6127,6168; LowProcess.cpp:2566",
      "reason": "AI Drop procedure call sites pass nullable ExtraDataList* plist into Actor::DropObject when dropping unmodified base-container items (pExtraObjectList == nullptr).",
      "parent_pkt": "PKT-w71c2a-01"
    },
    {
      "kind": "HORIZONTAL_SIBLING",
      "target": "src/Oblivion/AI/Actor.cpp (lines 9001+) & src/Oblivion/AI/CombatController.cpp (all CombatController::GetShowVerboseMessages() Interface::PrintLine calls)",
      "reason": "Audit remaining verbose combat PrintLine format strings for argument-count/type mismatches and other unbounded GMST sprintf calls.",
      "parent_pkt": "PKT-w71c2a-02"
    },
    {
      "kind": "CALLEE_CONTRACT",
      "target": "src/Oblivion/Magic/DisintegrateWeaponEffect.cpp:29-36 (DisintegrateWeaponEffect::Start)",
      "reason": "When pweapon == nullptr and CombatController::GetShowVerboseMessages() is enabled, line 36 unconditionally dereferences pweapon->GetFullName().",
      "parent_pkt": "PKT-w71c2a-03"
    },
    {
      "kind": "HORIZONTAL_SIBLING",
      "target": "src/Oblivion/AI/Actor.cpp:4671-4703 (MovetoMiddleLow) & 6250-6295 (MovetoMiddleHigh)",
      "reason": "Sibling MagicTarget::Dispel() and IsDying()->RunScript() re-entrancy before process replacement (can delete/null pCurrentProcess or resurrect process on disabled actor).",
      "parent_pkt": "PKT-w71c2a-05"
    },
    {
      "kind": "HORIZONTAL_SIBLING",
      "target": "src/Oblivion/AI/ProcessLists.cpp:3509-3600 (ProcessLists::ReferDestructorNullOut)",
      "reason": "Scrubbing of Actor::pMyKiller, pDialogueItemTarget, and DispModifierList only walks active process lists (skipping disabled/processless persistent actors) and never scrubs pTemplateActorBase (sibling to S-108).",
      "parent_pkt": "PKT-w71c2a-06"
    }
  ]
}
```

---

## EVIDENCE_PACKET: PKT-w71c2a-01

### 1. Header & Dedup Metadata
- **Packet ID:** `PKT-w71c2a-01`
- **Source Lead(s):** `L-w7-1c2a-02`
- **Slice / Audit Unit:** `AU-1C-2a` / `AU-1C-2-1`
- **Primary Location:** `src/Oblivion/AI/Actor.cpp:4332-4340` (`Actor::DropObject`)
- **Bug Class & Severity:** `PB-012` (`HIGH`)
- **Invariant Axes:** `RAW_PTR_LIFETIME`
- **Dedup / Open PR Status:** `NONE` (distinct from `G-154..G-183` and `S-1..S-108`; untouched by `fork#16`, `fork#41`, `fork#43`, `#115`)

### 2. Defect Claim & Violated Invariant
`Actor::DropObject` (`Actor.cpp:4312-4341`) explicitly accepts a nullable `ExtraDataList* apExtra` (copied into `list`) and enters the ownership-fixup block at `:4332` via `if (!list || !list->GetOwner() || ...)`. Line `:4334` guards `if (list && IsDead(false))`, proving `list` can be `nullptr` inside the block, yet line `:4339` unconditionally executes `list->SetOwnership(pPlayer->GetObjectReference())` whenever the actor is in an owned cell (`GetParentCell()->GetOwner() != nullptr`) and either the item's value is `<= fValueofItemForNoOwnership` or `IsDead(false)`. `ExtraDataList::SetOwnership` (`ExtraDataList.cpp:2639`) immediately dereferences `this` via `GetExtraData(EXTRA_OWNERSHIP)`, triggering a deterministic `0xC0000005` null-pointer crash. Multiple live non-player AI `Drop` procedure callers (`HighProcess.cpp:6557, 6594, 7681, 7718`, `MiddleHighProcess.cpp:6127, 6168`, `LowProcess.cpp:2566`) pass `plist == nullptr` whenever the dropped item comes from the NPC's unmodified base container (`pitem->pExtraObjectList == nullptr`).

### 3. Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
**Primary (`src/Oblivion/AI/Actor.cpp:4312-4342`):**
```cpp
TESObjectREFR* Actor::DropObject(TESObject* apobject, ExtraDataList* apExtra, SInt32 ainumber, NiPoint3* apPoint, NiPoint3* apRotate)
{
    ExtraDataList* pextra = (ExtraDataList*)apExtra;
    ExtraDataList* list = pextra;
    bool bworn = list ? list->GetWorn(false) : false;
    if (this == pPlayer && pCurrentProcess && pCurrentProcess->GetAnimAction() != ANIM_ACTION_NONE && bworn)
    {
        Interface::ShowText(sAnimationCanNotUnequip.uValue.str, 0, 1, -1.0f);
        return 0;
    }
    TESObjectCELL* pparentcell = GetParentCell();
    if (IsFormHeapMemoryLow() && pparentcell)
    {
        TESObjectREFR* plootbag = pparentcell->GetLootBag();
        if (plootbag || (plootbag = pparentcell->CreateLootBagAtRef(this)) != 0)
        {
            RemoveItem((TESBoundObject*)apobject, apExtra, ainumber, 0, 0, plootbag, 0, 0, 1, 0);
            return 0;
        }
    }
    if (!list || !list->GetOwner() || (list->GetOwner() && IsDead(false)))
    {
        if (list && IsDead(false))
            list->RemoveOwnership();
        if (GetParentCell() && GetParentCell()->GetOwner())
        {
            if (TESValueForm::GetFormValue(apobject) <= fValueofItemForNoOwnership.uValue.f || IsDead(false))
                list->SetOwnership(pPlayer->GetObjectReference());
        }
    }
    TESObjectREFR* pdroppedref = RemoveItem((TESBoundObject*)apobject, apExtra, ainumber, 0, 1, 0, apPoint, apRotate, 1, 0);
```

**Callee (`src/TESShared/ExtraDataList.cpp:2639-2650`):**
```cpp
void ExtraDataList::SetOwnership(TESForm* apOwner)
{
    ExtraOwnership* pOwnership = (ExtraOwnership*)GetExtraData(EXTRA_OWNERSHIP);
    if (pOwnership)
    {
        if (apOwner == 0)
            RemoveExtra(pOwnership, true);
        else
            pOwnership->pOwner = apOwner;
    }
    else if (apOwner != 0)
        AddExtra(new ExtraOwnership(apOwner));
}
```

**Caller (`src/Oblivion/AI/HighProcess.cpp:6495-6558`, same pattern in `LowProcess.cpp:2548-2566` & `MiddleHighProcess.cpp:6115-6127`):**
```cpp
            if (pitem)
            {
                ExtraDataList* plist = 0;
                if (pitem->pExtraObjectList)
                    plist = pitem->pExtraObjectList->m_item;
...
                else
                {
                    if (pitem->pExtraObjectList)
                        plist = pitem->pExtraObjectList->m_item;
...
                    apActor->DropObject(pitem->pContainerObj, plist, inumber, ppoint, 0);
                }
```

### 4. Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-003` (Dead preprocessor branch):** Active unconditional code in `Oblivion64.exe`.
- **`FP-004` (Caller-enforced invariant):** Disproven. `HighProcess.cpp:6497-6557`, `MiddleHighProcess.cpp:6115-6127`, and `LowProcess.cpp:2548-2566` explicitly initialize `plist = 0` and only assign `plist = pitem->pExtraObjectList->m_item` when `pitem->pExtraObjectList != nullptr`. Any unmodified base-container item (or plain item added via `AddItem` without extra data) has `pExtraObjectList == nullptr`, passing `apExtra == nullptr` into `Actor::DropObject`. (Note: `PlayerCharacter::DropObject` overrides `Actor::DropObject`, so the crash specifically affects non-player `Actor` instances.)
- **`FP-011` (Null-`this` check in callee):** Disproven. `ExtraDataList::SetOwnership` immediately calls `GetExtraData(EXTRA_OWNERSHIP)`, which reads `this->m_pData` / presence bitmask at offset `+0x08/+0x10`, faulting immediately on `this == nullptr`.

### 5. Minimal Stage-4 Runtime Repro Sketch
1. Launch `Oblivion64.exe` with a minimal `.esp` containing an owned interior cell (cell owner set, e.g., an NPC or faction) and an NPC carrying an unmodified low-value base item (`value <= fValueofItemForNoOwnership`, e.g., a 1-gold apple/caliper) with an AI `Drop` package targeting that cell/marker (not a container).
2. `coc` into the owned interior cell and let the NPC execute its `Drop` package.
3. Observe deterministic `0xC0000005` null-pointer read AV inside `ExtraDataList::SetOwnership` called from `Actor::DropObject` (`Actor.cpp:4339`).

---

## EVIDENCE_PACKET: PKT-w71c2a-02

### 1. Header & Dedup Metadata
- **Packet ID:** `PKT-w71c2a-02`
- **Source Lead(s):** `L-w7-1c2a-03`
- **Slice / Audit Unit:** `AU-1C-2a` / `AU-1C-2-1`
- **Primary Location:** `src/Oblivion/AI/Actor.cpp:6948-6951` and `src/Oblivion/AI/Actor.cpp:7026-7028` (`Actor::AttackHandling`)
- **Bug Class & Severity:** `PB-004` (`HIGH`)
- **Invariant Axes:** `BUFFER_ARITHMETIC`
- **Dedup / Open PR Status:** `NONE` (distinct from `G-166`/`S-93` which are in `MagicShaderHitEffect` and `InventoryChanges`; untouched by `fork#16`, `fork#41`, `fork#43`, `#115`)

### 2. Defect Claim & Violated Invariant
`Actor::AttackHandling` contains two deterministic memory-safety defects:
1. **Unbounded stack `sprintf` overflow (`Actor.cpp:6948-6950`):** When the player lands a sneak attack (`IsPc()`), `sprintf(buffer, "%s%d%s", sSuccessfulSneakAttackMain.uValue.str, (SInt32)sneakMult, sSuccessfulSneakAttackEnd.uValue.str)` writes two mod-editable GMST strings into a fixed 300-byte stack buffer `char buffer[300]` with no length bound. Any `.esp` GMST override or OBSE `SetGameSetting` whose combined output exceeds 299 bytes smashes the stack and trips `/GS` (`0xC0000409`).
2. **Format-string argument count & type mismatch (`Actor.cpp:7026-7028`):** When melee Reflect Damage triggers and `CombatController::GetShowVerboseMessages()` is enabled (toggled via console command `ToggleVerbose` / `TESScriptFunctions.cpp:6203`), `Interface::PrintLine("%.20s reflected %.1f points of %s damage to %.20s!", GetFullName(), ActorValue::GetActorValueName(ActorValue::HEALTH), target->GetFullName());` specifies **4** format conversions (`%.20s`, `%.1f`, `%s`, `%.20s`) but passes only **3** arguments (omitting `reflected`). The `const char*` `"Health"` is consumed as `%.1f`, `target->GetFullName()` is consumed as `%s`, and the 4th specifier `%.20s` reads an unpassed stack/register slot as a `const char*` pointer, triggering a `0xC0000005` AV.

### 3. Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
**Primary Site 1 (`src/Oblivion/AI/Actor.cpp:6946-6953`):**
```cpp
            if (IsPc())
            {
                char buffer[300];
                sprintf(buffer, "%s%d%s", sSuccessfulSneakAttackMain.uValue.str, (SInt32)sneakMult,
                    sSuccessfulSneakAttackEnd.uValue.str);
                Interface::ShowText(buffer, 0, 1, -1.0f);
            }
```

**Primary Site 2 (`src/Oblivion/AI/Actor.cpp:7015-7030`):**
```cpp
    if (!arrow && target->GetActorValue(ActorValue::REFLECT_DAMAGE) > 0)
    {
#if OBLIVION_VERSION < OBLIVION_1_2_0214
        float reflectPercent = target->GetActorFloatValue(ActorValue::REFLECT_DAMAGE) / 100.0f;
#else
        float reflectPercent = target->GetActorFloatValue(ActorValue::REFLECT_DAMAGE) / 100.0;
#endif
        float reflected = reflectPercent * damage;
        if (reflected > 0.0f)
        {
            DoDamage(reflected, 0.0f, target);
            damage -= reflected;
            if (CombatController::GetShowVerboseMessages())
                Interface::PrintLine("%.20s reflected %.1f points of %s damage to %.20s!", GetFullName(), ActorValue::GetActorValueName(ActorValue::HEALTH),
                    target->GetFullName());
        }
    }
```

**Console Toggle Caller (`src/TESShared/TESScriptFunctions.cpp:6201-6206`):**
```cpp
bool Script::ToggleVerboseFunction(SCRIPT_FUNCTION_ARGS)
{
    CombatController::SetShowVerboseMessages(CombatController::GetShowVerboseMessages() ? false : true);
    Interface::PrintLine("Verbose messages %s", CombatController::GetShowVerboseMessages() ? "shown." : "hidden.");
    return true;
}
```

### 4. Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-003` (Dead preprocessor branch):** Both sites compile unconditionally on `Oblivion64.exe`.
- **`FP-004` (Caller-enforced invariant):** Disproven for both sites. GMST `sSuccessfulSneakAttackMain` / `sSuccessfulSneakAttackEnd` are ordinary string GMSTs freely overridden by `.esp` plugins or OBSE `SetGameSetting` (same proven vector as `G-166` / `S-93`). `ToggleVerbose` is a live built-in console command directly flipping `CombatController::bShowVerboseMessages`.
- **Honest scope pruning:** Secondary Stage-1 notes regarding `target->pCurrentProcess` (`:6937`, `:7053`) and `GetAnimation()` (`:6962`) are not asserted as primary crashes because melee/arrow `AttackHandling` callers (`Actor.cpp:14893, 14910`, `ArrowProjectile.cpp:2173`) operate on active High-process 3D actors with live `pCurrentProcess` and `Animation`.

### 5. Minimal Stage-4 Runtime Repro Sketch
**Repro A (Stack overflow, `:6949`):**
1. Load `Oblivion64.exe` with a minimal `.esp` setting GMST `sSuccessfulSneakAttackMain` to a 320-byte ASCII string (or set via OBSE `SetGameSetting`).
2. Crouch behind any NPC (undetected) and land a melee or bow sneak attack.
3. Observe deterministic `/GS` stack buffer overrun (`0xC0000409`) in `Actor::AttackHandling`.

**Repro B (Format-string crash, `:7027`, vanilla zero-mod):**
1. In `Oblivion64.exe` from any save, open console and run `ToggleVerbose` (`tv` / `ToggleVerbose`).
2. Select a nearby NPC and give them Reflect Damage (`<ref>.modav ReflectDamage 50` or equip a vanilla Reflect Damage ring).
3. Strike the NPC with a melee weapon; observe `0xC0000005` AV inside `Interface::PrintLine` / `vsnprintf` reading the unpassed 4th `%.20s` pointer.

---

## EVIDENCE_PACKET: PKT-w71c2a-03

### 1. Header & Dedup Metadata
- **Packet ID:** `PKT-w71c2a-03`
- **Source Lead(s):** `L-w7-1c2a-04`
- **Slice / Audit Unit:** `AU-1C-2a` / `AU-1C-2-1`
- **Primary Location:** `src/Oblivion/AI/Actor.cpp:4091-4105` (`Actor::DamageEquipment`)
- **Bug Class & Severity:** `PB-012` (`HIGH`)
- **Invariant Axes:** `RAW_PTR_LIFETIME`
- **Dedup / Open PR Status:** `NONE` (distinct from `G-154..G-183` and `S-1..S-108`; untouched by `fork#16`, `fork#41`, `fork#43`, `#115`)

### 2. Defect Claim & Violated Invariant
When a non-player actor's drawn weapon or equipped shield breaks (`fhealth <= 0.0f`) in `Actor::DamageEquipment` (`Actor.cpp:4089-4106`), line `:4101` explicitly guards `node` against `nullptr` (`NiPoint3 pos = node ? node->GetWorldTransform().m_Translate : GetLocationOnReference();`), but line `:4103` immediately dereferences `node->GetWorldTransform().m_Rotate.ToEulerAnglesZXY(rot.z, rot.x, rot.y);` unconditionally. `MiddleHighProcess::GetShieldBone(GetBiped())` and `GetWeaponBone(GetBiped())` (`MiddleHighProcess.cpp:331-355`) return `nullptr` whenever the actor has no 3D/biped loaded (e.g., an NPC in `MiddleHighProcess` with an active `DisintegrateWeaponEffect` / `DisintegrateArmorEffect` cast before leaving High range, or a weapon/shield-wielding creature or custom-skeleton NPC whose skeleton lacks `Weapon`/`Shield`/`Torch` bone, or a bow-using creature where `pTorchBone` is null). Additionally, line `:4092` omits the `pCurrentProcess` null guard present in `:4091` before calling `pCurrentProcess->GetCurrentShield(1)`.

### 3. Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
**Primary (`src/Oblivion/AI/Actor.cpp:4086-4111`):**
```cpp
    apEquipment->SetItemHealth(fhealth, m_Extra.GetContainerChanges(), apEquipment->pExtraObjectList->GetItem(), true);
    if (parmor)
        ResetArmorRating();
    if (fhealth <= 0.0f)
    {
        if ((apEquipment->GetContainerObject() && apEquipment->GetContainerObject()->GetFormType() == WEAP_ID && pCurrentProcess && pCurrentProcess->GetWeaponDrawn())
            || (parmor && parmor->FillsBipedSlot(BO_SHIELD, false) && pCurrentProcess->GetCurrentShield(1)))
        {
            if (this != pPlayer && !apEquipment->GetContainerObject()->GetQuestObject())
            {
                NiAVObject* node;
                if (parmor)
                    node = this->pCurrentProcess->GetShieldBone(GetBiped());
                else
                    node = pCurrentProcess->GetWeaponBone(GetBiped());
                NiPoint3 pos = node ? node->GetWorldTransform().m_Translate : GetLocationOnReference();
                NiPoint3 rot;
                node->GetWorldTransform().m_Rotate.ToEulerAnglesZXY(rot.z, rot.x, rot.y);
                TESObjectREFR::SetDroppedItemData(this, DropObject(apEquipment->GetContainerObject(), apEquipment->pExtraObjectList->GetItem(), 1, &pos, &rot));
                return true;
            }
            UnEquipObject(apEquipment->GetContainerObject(), 1, apEquipment->pExtraObjectList->GetItem(), false, true, false);
        }
        return true;
    }
    return bresult;
```

**Callee (`src/Oblivion/AI/MiddleHighProcess.cpp:331-355`):**
```cpp
NiNode* MiddleHighProcess::GetWeaponBone(BipedAnim* apBiped)
{
    if (!apBiped)
        return bWeaponBow ? pTorchBone : pWeaponBone;
    return ((BipedAnim*)apBiped)->GetParentBone(BIPED_BONE_WEAPON);
}
...
NiNode* MiddleHighProcess::GetShieldBone(BipedAnim* apBiped)
{
    if (!apBiped)
        return pShieldBone;
    return ((BipedAnim*)apBiped)->GetParentBone(BIPED_BONE_SHIELD);
}
```

**Caller (`src/Oblivion/Magic/DisintegrateArmorEffect.cpp:54-63` & `DisintegrateWeaponEffect.cpp:23-31`):**
```cpp
void DisintegrateArmorEffect::Start()
{
    if (GetTarget())
    {
        Actor* pactor = this->pTarget->GetTargetAsActor();
        if (pactor)
        {
            pArmor = pactor->GetRandomWornArmor();
            if (this->pArmor)
            {
                pactor->DamageEquipment(pArmor, fMagnitude, true);
```

### 4. Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-003` (Dead preprocessor branch):** Active unconditional code in `Oblivion64.exe`.
- **`FP-004` (Caller-enforced invariant):** Disproven for `node == nullptr`. `Actor.cpp:4101` itself acknowledges `node` can be null (`node ? ... : GetLocationOnReference()`). When an actor is in `MiddleHighProcess` (unloaded 3D: `GetBiped() == nullptr`, `pWeaponBone == pShieldBone == nullptr` after `Set3D(0)`) or is a creature/custom skeleton lacking `Shield`/`Weapon` bone, `GetShieldBone`/`GetWeaponBone` returns `nullptr`, and `DisintegrateArmorEffect`/`DisintegrateWeaponEffect` (which tick on `MiddleHighProcess`+ per `FP-009`) or melee hits drive `DamageEquipment` directly to `:4103`.
- **Honest scope pruning:** Stage-1's secondary concern about `apEquipment->pExtraObjectList->GetItem()` (`:4086, :4104, :4107`) is caller-guarded (`GetWornItem` and `AddWorn` always allocate `pExtraObjectList` on worn `ItemChange` entries).

### 5. Minimal Stage-4 Runtime Repro Sketch
1. Launch `Oblivion64.exe` from any save; find a shield-wielding NPC (e.g., an Imperial Guard) or spawn a creature equipped with a shield/weapon whose skeleton lacks a `Shield` bone.
2. Cast a high-magnitude Disintegrate Armor (or Disintegrate Weapon) spell on a shield-bearing NPC whose 3D is unloaded in `MiddleHighProcess` (e.g., via delayed/over-time Disintegrate spell and stepping through a load door into an adjacent interior so the NPC demotes to `MiddleHighProcess` while the effect ticks, or targeting a creature with a shield/no `Shield` bone).
3. Observe `0xC0000005` null read AV at `Actor::DamageEquipment` (`Actor.cpp:4103`) on `node->GetWorldTransform()`.

---

## EVIDENCE_PACKET: PKT-w71c2a-04

### 1. Header & Dedup Metadata
- **Packet ID:** `PKT-w71c2a-04`
- **Source Lead(s):** `L-w7-1c2a-06`
- **Slice / Audit Unit:** `AU-1C-2a` / `AU-1C-2-1`
- **Primary Location:** `src/Oblivion/AI/Actor.cpp:5715-5731` and `src/Oblivion/AI/Actor.cpp:5833-5836` (`Actor::FinishInitLoadGame`)
- **Bug Class & Severity:** `PB-012` (`HIGH`)
- **Invariant Axes:** `RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`
- **Dedup / Open PR Status:** `NONE` (distinct from `G-154..G-183` and `S-1..S-108`; untouched by `fork#16`, `fork#41`, `fork#43`, `#115`)

### 2. Defect Claim & Violated Invariant
`Actor::FinishInitLoadGame` contains three verified defects, led by a deterministic missing-plugin load crash:
1. **Unchecked `GetCurrentAmmo(1)` null deref on dropped-`.esp` bow-draw load (`Actor.cpp:5835`):** If a non-godmode player saves while holding a drawn bow (`ANIM_ACTION_ATTACK_BOW_ARROW_ATTACHED`) with an `.esp`-supplied arrow equipped, and reloads that save after uninstalling the `.esp`, `InventoryChanges::InitLoadGame` removes the unresolved arrow so `pCurrentProcess->GetCurrentAmmo(1)` returns `nullptr`. However, `pquiver` (`BipedAnim::GetParentBone(BIPED_BONE_QUIVER)`, skeleton `Quiver` bone) and `parrow` (`MiddleHighProcess::pArrowBone`/`p1stPersonArrowBone`, resolved from the equipped vanilla bow's `ArrowBone` at `MiddleHighProcess.cpp:1091, 1096` during `Update3dModel` at `:5690`) are BOTH non-null. Line `:5835` then executes `pCurrentProcess->GetCurrentAmmo(1)->GetItemChangeObject()` unconditionally -> immediate `0xC0000005` crash on load.
2. **Guaranteed null-deref ternary (`Actor.cpp:5730`):** `worldObject = (ahkWorld*)(hkObject ? hkObject->getShapePhantom() : 0)->getWorld();` evaluates `(0)->getWorld()` when `hkObject == nullptr` (or `getShapePhantom() == nullptr`). `hkWorldObject::getWorld()` (`hkWorldObject.h:63`) is `return m_world;` with no null-`this` check, faulting immediately whenever the ternary's `: 0` branch is taken.
3. **Wrong `Actor*` argument passed to `SetSitSleepState` (`Actor.cpp:5716`):** On horse `FinishInitLoadGame`, `riderProcess->SetSitSleepState(this, (SIT_SLEEP_STATE)restoreState, 0, 0x7F);` passes `this` (the horse) instead of `prider`. Inside `MiddleHighProcess::SetSitSleepState` (`MiddleHighProcess.cpp:1242-1279`), `apActor->GetHorse()` is `0` for the horse (unlike `prider`), corrupting the horse's `bhkWorld::AdjustForceAddCount` and look angle instead of the rider's.

### 3. Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
**Primary Site 1 (`src/Oblivion/AI/Actor.cpp:5812-5849`):**
```cpp
    if (m_spData3D && pCurrentProcess && pCurrentProcess->GetAnimAction() == ANIM_ACTION_ATTACK_BOW_ARROW_ATTACHED)
    {
        BipedAnim* pbiped = this == pPlayer ? pPlayer->GetBiped(false) : GetBiped();
        SInt32 ibipedCount = 1;
        if (this == pPlayer)
            ibipedCount = 2;
        do
        {
            if (this == pPlayer && ibipedCount == 1)
                pbiped = pPlayer->GetBiped(true);
            NiAVObject* pquiver = pCurrentProcess->GetQuiverBone(pbiped);
            NiNode* parrow = pCurrentProcess->GetArrowBone(pbiped);
            if (pquiver && parrow)
            {
                NiAVObject* parrowObj = pquiver->GetObjectByName("Arrow:0");
                if (parrowObj)
                {
                    NiAVObject* parrowClone = (NiAVObject*)parrowObj->Clone();
                    parrow->m_kChildren.RemoveAll();
                    parrow->AttachChild(parrowClone, true);
                }
                if (this == pPlayer && !pPlayer->IsGodMode())
                {
                    SInt32 count = GetItemCountinContainer(pCurrentProcess->GetCurrentAmmo(1)->GetItemChangeObject());
```

**Primary Sites 2 & 3 (`src/Oblivion/AI/Actor.cpp:5711-5732`):**
```cpp
                UInt32 restoreState = prider->GetSitSleepState();
                if (restoreState == 3 || restoreState == 4 || restoreState == 5)
                    prider->PlaceActorOnHorse((Creature*)this);
                BaseProcess* riderProcess = prider->pCurrentProcess;
                if (riderProcess)
                    riderProcess->SetSitSleepState(this, (SIT_SLEEP_STATE)restoreState, 0, 0x7F);
            }
        }
    }
    if (pCurrentProcess)
    {
        WeaponObject* pweaponObject = SetHavokWeapon(pCurrentProcess->GetWeaponDrawn());
        bhkCharacterController* pcon = GetCharController();
        if (pweaponObject)
        {
            ahkWorld* worldObject = 0;
            if (pcon)
            {
                hkCharacterProxy* hkObject = (hkCharacterProxy*)((bhkRefObject*)pcon)->GethkObject();
                worldObject = (ahkWorld*)(hkObject ? hkObject->getShapePhantom() : 0)->getWorld();
            }
```

**Multi-Hop Callees:**
- `src/Oblivion/AI/MiddleHighProcess.cpp:358-363, 615-620, 1091-1096`:
  ```cpp
  NiNode* MiddleHighProcess::GetQuiverBone(BipedAnim* apBiped) {
      if (!apBiped) return pQuiverBone;
      return ((BipedAnim*)apBiped)->GetParentBone(BIPED_BONE_QUIVER);
  }
  NiNode* MiddleHighProcess::GetArrowBone(BipedAnim* apBiped) {
      if (apBiped == pPlayer->GetBiped(true)) return p1stPersonArrowBone;
      return pArrowBone;
  }
  // Set in AttachWeapon / bow 3D attach regardless of ammo:
  p1stPersonArrowBone = (NiNode*)BSUtilities::GetObjectByName(p3d, "ArrowBone");
  pArrowBone = (NiNode*)BSUtilities::GetObjectByName(p3d, "ArrowBone");
  ```
- `src/Havok/sdk/include/physics/hkdynamics/world/hkWorldObject.h:63`:
  ```cpp
  HK_FORCE_INLINE hkWorld* getWorld() const { return m_world; }
  ```
- `src/Oblivion/AI/MiddleHighProcess.cpp:1242-1255`:
  ```cpp
  void MiddleHighProcess::SetSitSleepState(Actor* apActor, SIT_SLEEP_STATE aeState, TESObjectREFR* apFurnitureRef, UInt8 acFurnitureIndex)
  {
      NiNode* node;
      if (apActor && (node = (NiNode*)apActor->Get3D()) != 0 && apActor != pPlayer)
      {
          bool bwasDown = cSitSleepState == 9 || cSitSleepState == 4;
          bool bisDown = aeState == SIT_SLEEP_IS_SLEEPING || aeState == SIT_SLEEP_IS_SITTING;
          if (!GetProcessLevel() && bwasDown && !bisDown)
              bhkWorld::AdjustForceAddCount(node, 0, 1, 0);
          else if (!GetProcessLevel() && bisDown && !bwasDown && !apActor->GetHorse())
              bhkWorld::AdjustForceAddCount(node, 1, 1, 0);
      }
  ```

### 4. Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-001` (Valid two-phase FormID swizzle):** Not applicable — `FinishInitLoadGame` runs *after* `InitLoadGame`, when missing-plugin ammo has already been discarded and `GetCurrentAmmo(1)` is legitimately `nullptr`.
- **`FP-003` (Dead preprocessor branch):** Active unconditional code in `Oblivion64.exe`.
- **`FP-004` (Caller-enforced invariant):** Disproven. `pquiver` (skeleton bone) and `parrow` (bow `ArrowBone`) do not require equipped ammo, so removing an arrow `.esp` (a routine modded-game event) deterministically reaches `:5835` with `GetCurrentAmmo(1) == nullptr`.
- **`FP-011` (Null-`this` check):** Disproven. `hkWorldObject::getWorld()` directly loads `m_world` from `this`, and `ItemChange::GetItemChangeObject()` loads `pContainerObj` from `this`.
- **Honest scope pruning:** Stage-1's note on `GetObjectPalette()` (`:5768`) is a standard Gamebryo invariant (`NiControllerManager` always allocates its `NiAVObjectPalette` when created).

### 5. Minimal Stage-4 Runtime Repro Sketch
1. Launch `Oblivion64.exe` with a tiny dummy `.esp` defining one `AMMO` record (`TestArrow`).
2. Give player a vanilla bow (`player.additem 0002521D 1`) and `TestArrow` (`player.additem <XX000800> 10`), equip both, hold attack to nock/draw the bow (`ANIM_ACTION_ATTACK_BOW_ARROW_ATTACHED`), and execute `save bow_draw_test` (while bow is drawn; non-godmode).
3. Exit, disable/remove the dummy `.esp`, relaunch `Oblivion64.exe`, and `load bow_draw_test`.
4. Observe deterministic `0xC0000005` null read AV at `Actor::FinishInitLoadGame` (`Actor.cpp:5835`).

---

## EVIDENCE_PACKET: PKT-w71c2a-05

### 1. Header & Dedup Metadata
- **Packet ID:** `PKT-w71c2a-05`
- **Source Lead(s):** `L-w7-1c2a-07`
- **Slice / Audit Unit:** `AU-1C-2a` / `AU-1C-2-1`
- **Primary Location:** `src/Oblivion/AI/Actor.cpp:4561-4595` (`Actor::MovetoLow`; siblings `MovetoMiddleLow:4671-4703`, `MovetoMiddleHigh:6250-6295`)
- **Bug Class & Severity:** `PB-012` (`HIGH`)
- **Invariant Axes:** `RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`
- **Dedup / Open PR Status:** `NONE` (distinct from `G-154..G-183` and `S-1..S-108`; untouched by `fork#16`, `fork#41`, `fork#43`, `#115`)

### 2. Defect Claim & Violated Invariant
`Actor::MovetoLow` invokes two synchronous script-execution entry points **before** unlinking the actor from `aeCurrentList` and replacing `pCurrentProcess`:
1. `MagicTarget::Dispel()` (`Actor.cpp:4561`), which runs `ScriptEffect::Finish()` (`ScriptEffect.cpp:52-58`) synchronously for any active scripted magic effect; and
2. `RunScript()` (`Actor.cpp:4568`, inside `if (IsDying())` immediately after `pCurrentProcess->FinishDying(this)`), which runs the actor's `Begin OnDeath` script block (`TESObjectREFR.cpp:1267-1297`).

If either script executes `Disable` on the actor (a ubiquitous vanilla and mod pattern in `Begin OnDeath` / `ScriptEffectFinish`), `TESObjectREFR::Disable()` (`TESObjectREFR.cpp:6075-6090`) removes `this` from `g_processManager`, **deletes `pCurrentProcess`**, and sets **`pCurrentProcess = 0`**. When `Dispel()` / `RunScript()` returns to `Actor::MovetoLow`, line `:4578` unconditionally executes `if (pCurrentProcess->pCurrentPackage && ...)` (and `:4567` / `:4570` if nulled by `Dispel()`), causing an immediate `0xC0000005` null-pointer crash. Similarly, in `Actor::MovetoMiddleHigh` (`:6255-6283`), `Disable()` inside `RunScript()` faults at `:6259` (`pCurrentProcess->GetCurrentFurniture()` if sitting/sleeping) or allocates and re-inserts a brand-new `MiddleHighProcess` into `g_processManager` onto a disabled actor.

### 3. Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
**Primary (`src/Oblivion/AI/Actor.cpp:4557-4595`):**
```cpp
    UInt32 aeCurrentList = pCurrentProcess->GetProcessLevel();
    Actor::DispelPermanentMagic();
    if (aeCurrentList == 1 || aeCurrentList == 0)
        UnloadPermanentMagic();
    MagicTarget::Dispel();
    if (!pDataHandler->GetClearingData() && !pSaveLoadGame->GetLoading())
        g_processManager.RemoveActorInDetectionLists(this);
    if (IsDying())
    {
        DoDeathStuff();
        pCurrentProcess->FinishDying(this);
        RunScript();
    }
    else if (IsDead(false) && !pCurrentProcess->GetProcessLevel())
        SetHavokDeath(true);
    g_processManager.RemoveReference(this, (PROCESS_TYPE)aeCurrentList);
    bool baddcombat = false;
    TESForm* ptarget = 0;
    UInt8 bevalflag;
    bevalflag = IsContinuingPackageforPC();
    bool startCombat = false;
    if (pCurrentProcess->pCurrentPackage && pCurrentProcess->pCurrentPackage->IsInterruptPackage())
    {
...
    }
    LowProcess* pNewProcess = new LowProcess;
    pNewProcess->Copy(pCurrentProcess);
    delete pCurrentProcess;
    pCurrentProcess = pNewProcess;
```

**Re-Entrant Script & Teardown Callees:**
- `src/TESShared/TESObjectREFR.cpp:1286-1296` (`TESObjectREFR::RunScript`):
  ```cpp
    Script* pScript = pList->GetScript();
    if (pScript)
    {
        ScriptLocals* pscriptlocals = pList->GetScriptLocals();
        if (pScript->Run(this, pscriptlocals, 0, 0))
            bInvalidateCellList = true;
  ```
- `src/Oblivion/Magic/ScriptEffect.cpp:52-58`:
  ```cpp
  void ScriptEffect::Finish()
  {
      if (pScript)
      {
          if (!pSaveLoadGame->GetSaveGameLoading() || pSaveLoadGame->GetIniting())
              this->pScript->RunScriptEffectFinish(pTarget->GetTargetStatsObject(), pEffectLocals);
      }
  ```
- `src/TESShared/TESObjectREFR.cpp:6075-6090` (`TESObjectREFR::Disable`):
  ```cpp
        g_processManager.RemoveReference((MobileObject*)this, ((MobileObject*)this)->GetCurrentProccesType());
        ...
        if (((MobileObject*)this)->GetCurrentAIProcess())
        {
            ...
            if (((MobileObject*)this)->GetCurrentAIProcess())
                delete ((MobileObject*)this)->GetCurrentAIProcess();
            ((MobileObject*)this)->pCurrentProcess = 0;
        }
  ```

### 4. Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-003` (Dead preprocessor branch):** Active unconditional code in `Oblivion64.exe`.
- **`FP-004` (Caller-enforced invariant):** Disproven for the `Dispel()`/`RunScript()` re-entrancy path: `pCurrentProcess` is non-null on entry, then synchronously destroyed and nulled by `this->Disable()` invoked from the actor's own `Begin OnDeath` or `Begin ScriptEffectFinish` script.
- **`FP-011` / Honest scope pruning:** Stage-1's primary claim about `pCurrentProcess->GetCommandingActor()->IsPc()` at `Actor.cpp:4605` is **non-crashing on Windows x64 MSVC** because `Actor::IsPc()` (`Actor.cpp:7324`) is non-virtual `return this == (Actor*)pPlayer;` and never dereferences `this` (same class as `FP-011`). Likewise, `pCurrentProcess` on entry (`:4557`) is non-null across all three callers (`Actor.cpp:1766`, `MobileObject.cpp:320`, `TESObjectREFR.cpp:802`). The surviving defect is strictly the synchronous `Dispel()` / `RunScript()` -> `Disable()` -> null `pCurrentProcess` crash at `:4567/:4570/:4578`.

### 5. Minimal Stage-4 Runtime Repro Sketch
1. Launch `Oblivion64.exe` with a minimal `.esp` placing a persistent NPC with an attached object script: `Begin OnDeath; Disable; End` (or cast a custom spell whose `Begin ScriptEffectFinish; Disable; End` runs on dispel).
2. Kill the NPC (so `eLifeState == ACTOR_LIFE_STATE_DYING`) or cast the `ScriptEffectFinish`-`Disable` spell on the persistent NPC, then immediately `coc` to a distant interior cell (triggering `Actor::ChangeProcessLevel` -> `MovetoLow` on the persistent NPC).
3. Observe deterministic `0xC0000005` null read AV at `Actor::MovetoLow` (`Actor.cpp:4578` `pCurrentProcess->pCurrentPackage`).

---

## EVIDENCE_PACKET: PKT-w71c2a-06

### 1. Header & Dedup Metadata
- **Packet ID:** `PKT-w71c2a-06`
- **Source Lead(s):** `L-w7-1c2a-09`
- **Slice / Audit Unit:** `AU-1C-2a` / `AU-1C-2-1`
- **Primary Location:** `src/Oblivion/AI/Actor.cpp:3530-3614` (`Actor::Revert`), `3481-3511` (`Actor::SaveGame`), `src/Oblivion/AI/ProcessLists.cpp:3509-3600` (`ProcessLists::ReferDestructorNullOut`)
- **Bug Class & Severity:** `PB-001` (`HIGH`, also `PB-003`)
- **Invariant Axes:** `RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`
- **Dedup / Open PR Status:** `NONE` (distinct from `S-108` which covers `ExtraPackage::pTarg` & `ExtraFollower::pActorlist`; `Actor::GetSaveSize` `:3360-3410` UInt16 wrap is noted as a sibling to `S-1`/`S-59`/`S-85`; untouched by `fork#16`, `fork#41`, `fork#43`, `#115`)

### 2. Defect Claim & Violated Invariant
`Actor` stores three raw non-refcounted form pointers — `Actor* pMyKiller` (`Actor.h:1533`), `Actor* pDialogueItemTarget` (`Actor.h:1568`), and `TESActorBase* pTemplateActorBase` (`Actor.h:1557`) — that are serialized directly in `Actor::SaveGame` (`Actor.cpp:3483-3484`, `:3490-3491`, `:3507-3508`) by dereferencing `->GetFormID()`. Two compounding lifetime flaws allow these raw pointers to dangle to freed heap memory:
1. **`Actor::Revert` (`Actor.cpp:3530-3614`) clears `pAddMovementBlocked = 0` (`:3607`) and calls `GetOffHorseQuick()` (`:3533`), but NEVER clears `pMyKiller`, `pDialogueItemTarget`, or `pTemplateActorBase`.**
2. **`ProcessLists::ReferDestructorNullOut` (`ProcessLists.cpp:3509-3600`) only scans actors currently linked into the 5 active process lists (`HIGH`, `MIDDLE_HIGH`, `MIDDLE_LOW`, `LOW`, `TempShouldMoveList`) — and for `pMyKiller`, also skips any actor with `!pproc` (`:3541`) — while NEVER scrubbing `pTemplateActorBase` at all.**

When a persistent actor `A` is killed by a dynamic `0xFFxxxxxx` actor `B` (setting `A->pMyKiller = B` at `Actor.cpp:14369`) — or has `A->pDialogueItemTarget = B` — and `A` is subsequently disabled (`TESObjectREFR::Disable()` unlinks `A` from all process lists and deletes `A->pCurrentProcess`), destroying `B` (via summon expiry, `B.disable` + `pcb`, or `TESSaveLoadGame::RevertForm` -> `DeleteForm(B)` during `LoadGame`) runs `ReferDestructorNullOut(B)` which completely misses `A`. Even if `LoadGame` reverts `A` via `TESSaveLoadGame::RevertForm(A)` -> `Actor::Revert`, `A->pMyKiller` / `A->pDialogueItemTarget` remains a dangling pointer to freed `B`. The next `save` executes `this->pMyKiller->GetFormID()` (`Actor.cpp:3484`) or `this->pDialogueItemTarget->GetFormID()` (`Actor.cpp:3508`), faulting immediately (`0xC0000005` UAF under `--guard-heap 1`).
*(Secondary note: `Actor::GetSaveSize` `:3360-3410` also accumulates `DispModifierList` and `CastPowers.ItemsInList() * 8` into unsaturated `UInt16 isize`, sibling to `S-1`/`S-59`/`S-85`.)*

### 3. Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
**Primary Site 1 (`src/Oblivion/AI/Actor.cpp:3580-3614`, `Actor::Revert`):**
```cpp
    MobileObject::Revert(aiFlags);
    if (aiFlags & CHANGE_ACTOR_DISPOSITION_MODIFIERS)
    {
        BSSimpleList<DispositionModifier*>* pmodlist = &DispModifierList;
        while (pmodlist && !pmodlist->IsEmpty())
        {
            delete pmodlist->m_item;
            pmodlist->RemoveHead();
        }
    }
    if (aiFlags & CHANGE_ACTOR_SCRIPT_MODIFIERS)
        pScriptModifiers.Revert();
    if (pSaveLoadGame->GetRevertBefore())
    {
        ResetFaceData();
        if (GetCurrentAIProcess())
        {
            BSFaceGenAnimationData* panimData = this->pCurrentProcess->GetFaceAnimationData(this);
            if (panimData)
                panimData->SetDead(0, 1);
        }
        DeleteCastPowers();
        bMurderAlarm = 0;
        pAddMovementBlocked = 0;
        iVisFlags = 0;
        bWasInFrustum = 1;
        bSetOnDeath = 0;
        bInWater = 0;
        bDeadFlag = 0;
    }
}
```

**Primary Site 2 (`src/Oblivion/AI/Actor.cpp:3481-3511`, `Actor::SaveGame`):**
```cpp
    if (pSaveLoadGame->GetCurrentVersion() >= 0x32)
    {
        UInt32 imyKillerID = 0;
        if (pMyKiller)
            imyKillerID = this->pMyKiller->GetFormID();
        SaveNumericID(&imyKillerID, 4);
    }
    if (pSaveLoadGame->GetCurrentVersion() >= 0x3C)
    {
        UInt32 itemplateActorBaseID = 0;
        if (pTemplateActorBase)
            itemplateActorBaseID = this->pTemplateActorBase->GetFormID();
        SaveNumericID(&itemplateActorBaseID, 4);
    }
...
    if (pSaveLoadGame->GetCurrentVersion() >= 0x61)
    {
        UInt32 idialogueItemTargetID = 0;
        if (pDialogueItemTarget)
            idialogueItemTargetID = this->pDialogueItemTarget->GetFormID();
        pSaveLoadGame->SaveNumericID(&idialogueItemTargetID, 4);
    }
```

**Multi-Hop Scrubbing Gap (`src/Oblivion/AI/ProcessLists.cpp:3509-3583`, `ReferDestructorNullOut`):**
```cpp
    for (SInt32 i = 0; i < 5; i++)
    {
        BSSimpleList<MobileObject*>* plist;
        if (i == 0) plist = GetReferenceProcessList(PROCESS_TYPE_HIGH)->GetHead();
        else if (i == 1) plist = GetReferenceProcessList(PROCESS_TYPE_MIDDLE_HIGH)->GetHead();
        else if (i == 2) plist = GetReferenceProcessList(PROCESS_TYPE_MIDDLE_LOW)->GetHead();
        else if (i == 3) plist = GetReferenceProcessList(PROCESS_TYPE_LOW)->GetHead();
        else plist = (BSSimpleList<MobileObject*>*)&TempShouldMoveList;
        for (; plist && !plist->IsEmpty(); plist = plist->m_pkNext)
        {
            ...
            BaseProcess* pproc = pactor->GetCurrentAIProcess();
            if (pactor->GetDialogueItemTarget() == apActor)
                pactor->SetDialogueItemTarget(0);
            ...
            if (!pproc)
                continue;
            ...
            if (pactor->pMyKiller == apActor)
                pactor->pMyKiller = 0;
```
- `TESObjectREFR::Disable()` (`TESObjectREFR.cpp:6075-6089`) unlinks `this` from `g_processManager` and sets `pCurrentProcess = 0`, permanently hiding disabled persistent actors from `ReferDestructorNullOut`.

### 4. Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-001` (Valid two-phase FormID swizzle):** Disproven — this is a live raw `Actor*` dangling across `Disable()` + `~Actor()` and across `Actor::Revert()` (when `A` has no change record in the loaded save, `LoadGame`/`InitLoadGame` never run on `A`, leaving the stale raw pointer intact).
- **`FP-003` (Dead preprocessor branch):** Active unconditional code in `Oblivion64.exe`.
- **`FP-004` (Caller-enforced invariant):** Disproven — disabling a dead persistent NPC (standard quest cleanup) and purging or expiring its `0xFFxxxxxx` killer (summoned creature / `PlaceAtMe` NPC) is completely legal gameplay.
- **`FP-009` / `FP-010`:** Checked and not applicable (`pMyKiller` / `pDialogueItemTarget` live directly on `Actor`, not `ActiveEffectList`, and `0xFFxxxxxx` actors are freed on summon expiry / `pcb` / `RevertForm`).

### 5. Minimal Stage-4 Runtime Repro Sketch
1. Launch `Oblivion64.exe --guard-heap 1` from any save; create an early baseline save (`save base_clean`).
2. Locate a persistent non-essential NPC `A` (e.g., an Imperial City NPC) and spawn a dynamic `0xFFxxxxxx` actor `B` via `player.placeatme <NPC_or_Creature_BaseID> 1`.
3. Have `B` kill `A` (e.g., `B.startcombat A`, or console `A.kill B`), setting `A->pMyKiller = B`.
4. Disable `A` (`A.disable` — unlinks `A` from `g_processManager` and clears `A->pCurrentProcess`).
5. Destroy `B` (`B.disable`, `coc TestingHall`, `pcb` — frees `B` while `ReferDestructorNullOut(B)` misses disabled `A`).
6. Execute `save uaf_test` (or `load base_clean` — which calls `RevertForm(A)` -> `Actor::Revert` without clearing `pMyKiller` — then trigger a change on `A` and `save uaf_test`).
7. Observe deterministic `0xC0000005` UAF read AV at `Actor::SaveGame` (`Actor.cpp:3484` `this->pMyKiller->GetFormID()`).

---

## EVIDENCE_PACKET: PKT-w71c2a-07

### 1. Header & Dedup Metadata
- **Packet ID:** `PKT-w71c2a-07`
- **Source Lead(s):** `L-w7-1c2a-12`
- **Slice / Audit Unit:** `AU-1C-2a` / `AU-1C-2-1`
- **Primary Location:** `src/Oblivion/AI/Actor.cpp:4971-4979` (`Actor::UpdateTimedSystems`)
- **Bug Class & Severity:** `PB-012` (`HIGH`)
- **Invariant Axes:** `RAW_PTR_LIFETIME`
- **Dedup / Open PR Status:** `NONE` (distinct from `G-154..G-183` and `S-1..S-108`; untouched by `fork#16`, `fork#41`, `fork#43`, `#115`)

### 2. Defect Claim & Violated Invariant
`Actor::UpdateTimedSystems` (`Actor.cpp:4958-4980`) calls `UpdateMagic(fdelta)` at line `:4971`, checks `if (!IsDead(false))` at `:4972`, and then executes the reversed null check at line `:4979`:
`if ((pCurrentProcess->GetMoveMode() & 0x200) && pCurrentProcess && (pCurrentProcess->GetMoveMode() & 0xF))`
dereferencing `pCurrentProcess` **before** testing `&& pCurrentProcess`. `UpdateMagic(fdelta)` ticks active `MagicTarget` effects synchronously, invoking `ScriptEffect::Update` (`ScriptEffect.cpp:68`) and `ScriptEffect::Finish` (`ScriptEffect.cpp:52`). Any spell effect script executing `Disable` on a live actor calls `TESObjectREFR::Disable()` (`TESObjectREFR.cpp:6089`), which deletes `pCurrentProcess` and sets `pCurrentProcess = 0`. Control returns to `Actor::UpdateTimedSystems` while `!IsDead(false)` is still true, and line `:4979` immediately faults (`0xC0000005`) calling `((BaseProcess*)0)->GetMoveMode()`.

### 3. Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
**Primary (`src/Oblivion/AI/Actor.cpp:4958-4981`):**
```cpp
void Actor::UpdateTimedSystems(float afClockTime)
{
    float fdelta = afClockTime - fLastUpdate;
    if (this->fLastUpdate > afClockTime || this->fLastUpdate < 0.0f)
    {
        fLastUpdate = afClockTime;
        fdelta = 0.0f;
        if (afClockTime > 0.0f && afClockTime < 0.3f)
        {
            fLastUpdate = 0.0f;
            fdelta = afClockTime;
        }
    }
    UpdateMagic(fdelta);
    if (!IsDead(false))
    {
        if (GetCombatController() && (!pPlayer->GetInChargen() || !pPlayer->IsSleepingorResting()))
        {
            UpdateCombat(fdelta);
            m_Extra.IncrementFriendHitTimer(this);
        }
        if ((pCurrentProcess->GetMoveMode() & 0x200) && pCurrentProcess && (pCurrentProcess->GetMoveMode() & 0xF))
        {
```

**Multi-Hop Callees:**
- `src/Oblivion/Magic/ScriptEffect.cpp:52-73`:
  ```cpp
  void ScriptEffect::Finish()
  {
      if (pScript)
      {
          if (!pSaveLoadGame->GetSaveGameLoading() || pSaveLoadGame->GetIniting())
              this->pScript->RunScriptEffectFinish(pTarget->GetTargetStatsObject(), pEffectLocals);
      }
      ...
  }
  void ScriptEffect::Update(float afSecondsElapsed)
  {
      if (pScript)
          this->pScript->RunScriptEffectUpdate(pTarget->GetTargetStatsObject(), pEffectLocals, afSecondsElapsed);
  }
  ```
- `src/TESShared/TESObjectREFR.cpp:6086-6089` (`TESObjectREFR::Disable`):
  ```cpp
            if (((MobileObject*)this)->GetCurrentAIProcess())
                delete ((MobileObject*)this)->GetCurrentAIProcess();
            ((MobileObject*)this)->pCurrentProcess = 0;
  ```

### 4. Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-003` (Dead preprocessor branch):** Active unconditional code in `Oblivion64.exe`.
- **`FP-004` (Caller-enforced invariant):** Disproven. Although callers (`Actor::Process:4906`, `PlayerCharacter.cpp:1557, 5753`, `ProcessLists.cpp:3682`) enter `UpdateTimedSystems` with `pCurrentProcess != nullptr`, `UpdateMagic(fdelta)` at `:4971` synchronously runs `ScriptEffect::Update`/`Finish` on the actor, which can legitimately call `Disable` (nulling `pCurrentProcess`) right before `:4979`. Line `:4979`'s own `&& pCurrentProcess` proves the author intended to guard against null `pCurrentProcess` here and wrote the operands in the wrong order.
- **Honest scope pruning:** Stage-1's companion claim on `Actor::UpdateCombat` (`Actor.cpp:4494`) is currently guarded by `Actor.cpp:4470` (`if (... || GetTarget()->GetDisabled() || GetTarget()->GetDelete()) return;`), since all runtime `pCurrentProcess = 0` sites occur on `Disable()`/`Delete`/dtor. Only `Actor::UpdateTimedSystems:4979` is asserted here.

### 5. Minimal Stage-4 Runtime Repro Sketch
1. Launch `Oblivion64.exe` with a minimal `.esp` containing a targeted spell with a `ScriptEffect` (`Begin ScriptEffectUpdate; Disable; End` or `Begin ScriptEffectFinish; Disable; End` with 1 s duration).
2. Add the spell to the player (`player.addspell <XX000800>`) and cast it on any nearby live NPC.
3. On the next `Actor::Process` -> `Actor::UpdateTimedSystems` tick (`UpdateMagic` runs the script effect -> `Disable` nulls `pCurrentProcess`), observe deterministic `0xC0000005` null deref AV at `Actor.cpp:4979` (`pCurrentProcess->GetMoveMode()`).