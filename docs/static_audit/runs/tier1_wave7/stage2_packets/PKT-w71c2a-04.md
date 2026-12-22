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
