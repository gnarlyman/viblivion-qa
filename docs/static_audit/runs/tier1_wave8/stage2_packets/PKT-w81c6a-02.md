## EVIDENCE_PACKET: PKT-w81c6a-02

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c6a-02`
- **Merged Stage-1 Leads:** `["w8_1c6_a-L03", "w8_1c6_a-L04"]`
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/MobileObject.cpp:652-654` (`MobileObject::MoveHavok`) & `src/Oblivion/AI/MobileObject.cpp:822-871` (`MobileObject::Move`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#115, gnarlyman/viblivion#16)_STILL_PRESENT` *(PR `#115` and `gnarlyman/viblivion#16` edit `MobileObject.cpp:920-930` quadruped pitch math only, leaving `:652-654` and `:847-871` untouched. `MoveHavok:653` is a horizontal sibling of `S-124` `Actor.cpp:5730`; `Move:855` directly closes `RIP-289` from `S-128`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`MobileObject` Havok helpers must guard nullable `bhkCharacterController*`, `hkCharacterProxy*`, `hkShapePhantom*`, and `NiAVObject*` (`Get3D()`) pointers before dereferencing them.
1. In `MobileObject::MoveHavok` (`MobileObject.cpp:652-654`), `(hkObject ? hkObject->getShapePhantom() : 0)->getWorld()` chains `hkWorldObject::getWorld()` (which reads `m_world` with no `if (this)` check, as established in `S-124`) directly onto the `: 0` ternary branch, guaranteeing a `0xC0000005` null dereference whenever `phkObject == nullptr` or `getShapePhantom() == nullptr`.
2. In `MobileObject::Move` (`MobileObject.cpp:847-871`), when `iHavokSkipFrameCountTEST:Havok` is non-zero (configurable via `Oblivion.ini` or console `SetINISetting`), line `855` unconditionally dereferences `pcon->QSupported()` before the function's own `if (pcon && ...)` null guard at line `871`, and lines `860-866` unconditionally dereference `Get3D()->GetLocalTransform()` / `SetTranslate()`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

#### 1. `src/Oblivion/AI/MobileObject.cpp:630-660` (`MobileObject::MoveHavok`)
```cpp
void MobileObject::MoveHavok(bool abForceRec)
{
    bhkCharacterController* pcon = GetCharController();
    if (!pcon)
        return;
    Actor* pactor = IsActor() ? (Actor*)this : 0;
    bool bdead;
    if (pactor && pactor->GetLifeState() == ACTOR_LIFE_STATE_DEAD)
        bdead = true;
    else
        bdead = false;
    TESObjectCELL* pcell = GetParentCell();
    bhkWorld* pw;
    if (pcell)
    {
        if (pcell->GetInterior())
            pw = (bhkWorld*)pcell->GetExtra()->GetBHKWorld();
        else
            pw = TESObjectCELL::ExteriorWorld();
    }
    else
        pw = 0;
    hkCharacterProxy* hkObject = (hkCharacterProxy*)pcon->GethkObject();
    ahkWorld* worldObject = (ahkWorld*)(hkObject ? hkObject->getShapePhantom() : 0)->getWorld();
    bhkWorld* poldW;
    if (worldObject)
        poldW = (bhkWorld*)worldObject->getUserData();
    else
        poldW = 0;
```

#### 2. `src/BSHavok/bhkCharacterController.cpp:858-866` (Proof `phkObject` and `getShapePhantom()` are nullable)
```cpp
bool bhkCharacterController::SetShape(bhkShape* apShape, const hkVector4& arPos)
{
    if (!this || !phkObject)
        return false;
    hkShapePhantom* pp = static_cast<ahkCharacterProxy*>(phkObject)->getShapePhantom();
    if (!pp)
        return false;
```

#### 3. `src/Oblivion/AI/MobileObject.cpp:820-874` (`MobileObject::Move`)
```cpp
bhkCharacterController* MobileObject::Move(float afDeltaTime, NiPoint3& arDeltaMove, UInt32 aiMoveDir)
{
    bhkCharacterController* pcon = GetCharController();
    bool bisProjectile = IsProjectile();
    ...
    NiPoint3 newPos;
    NiPoint3 current;
    if (iHavokSkipFrameCount.uValue.u)
    {
        if (iLastFrameCounter != Main::iFrameCounter)
        {
            UInt32 iFrameCounter = Main::iFrameCounter % (iHavokSkipFrameCount.uValue.u + 1);
            iLastFrameCounter = Main::iFrameCounter;
            bSkipHavokThisFrame = iFrameCounter != 0;
        }
        if (bSkipHavokThisFrame && pcon->QSupported())
        {
            NiMatrix3 rot;
            rot.MakeZRotation(data.Angle.z);
            arDeltaMove = rot * arDeltaMove;
            NiPoint3 translate = arDeltaMove + Get3D()->GetLocalTransform().m_Translate;
            Get3D()->SetTranslate(translate);
            return pcon;
        }
        NiNode* node = (NiNode*)Get3D();
        NiPoint3* refPos = (NiPoint3*)&GetLocationOnReference();
        NiPoint3 offset = node->GetLocalTransform().m_Translate - *refPos;
        NiMatrix3 rot;
        rot.MakeZRotation(data.Angle.z);
        arDeltaMove += rot.Inverse() * offset;
    }
    if (pcon && !static_cast<TESObjectREFR*>(this)->IsDead(true))
```
*(Setting declaration at `src/Oblivion/AI/MobileObject.cpp:116`: `SettingT<INISettingCollection> iHavokSkipFrameCount("iHavokSkipFrameCountTEST:Havok", 0);`)*

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Sink 1 | `MobileObject::MoveHavok` (`MobileObject.cpp:652-654`) | `NO` | Evaluates `(hkObject ? hkObject->getShapePhantom() : 0)->getWorld()` without checking the result of the ternary before calling `->getWorld()`. |
| Sink 2 | `MobileObject::Move` (`MobileObject.cpp:855, 860-866`) | `NO` | Dereferences `pcon->QSupported()` before `if (pcon && ...)` at `:871`, and dereferences `Get3D()` without null checks whenever `iHavokSkipFrameCountTEST:Havok != 0`. |
| Nullable Proof | `bhkCharacterController::SetShape` (`bhkCharacterController.cpp:860-865`) & `bhkCharacterController.h:568` | `YES` | Explicitly guards both `!phkObject` and `!getShapePhantom()`. |
| Nullable Proof (`pcon`) | `MobileObject::Move` (`MobileObject.cpp:871, 975-982`) | `YES` | Line `:871` explicitly handles `pcon == nullptr` via the non-Havok fallback path (`:975-982`), proving `Move()` is reachable with `pcon == nullptr`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..T3`)
- **Path A (`MoveHavok:653`):**
  - **T0:** An actor or mobile object has a `bhkCharacterController` whose `phkObject` or `getShapePhantom()` is null (e.g., mid-load/uninitialized controller or unloaded interior cell transition, identical precondition to `S-124`).
  - **T1:** `MobileObject::InitHavok()` (`MobileObject.cpp:1143`) or `MobileObject::MovetoHigh()` (`:259`) invokes `MoveHavok(0)`.
  - **T2:** Line `653` evaluates `(hkObject ? hkObject->getShapePhantom() : 0)->getWorld()` on `nullptr` -> immediate `0xC0000005` read AV.
- **Path B (`Move:855, 860-866`, zero mods):**
  - **T0:** Launch `Oblivion64.exe` with `iHavokSkipFrameCountTEST=1` in `[Havok]` of `Oblivion.ini` (or run console `SetINISetting "iHavokSkipFrameCountTEST:Havok" 1`).
  - **T1:** Any `MobileObject` (e.g., an NPC in `MiddleHighProcess` without 3D/controller, or a projectile/actor moving before `InitHavok()` / after `DetachCharController()`) calls `MobileObject::Move(...)`.
  - **T2:** On a skipped frame (`bSkipHavokThisFrame == true`), line `855` dereferences `pcon->QSupported()` with `pcon == nullptr` (or line `860` dereferences null `Get3D()`) -> immediate `0xC0000005`. On a non-skipped frame, line `866` dereferences null `Get3D()` -> immediate `0xC0000005`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:**
  - `Actor::FinishInitLoadGame` (`src/Oblivion/AI/Actor.cpp:5730`) has the exact same `(ahkWorld*)(hkObject ? hkObject->getShapePhantom() : 0)->getWorld()` bug (already tracked as `S-124`).
  - `Actor::Resurrect` (`src/Oblivion/AI/Actor.cpp:10541`) is `S-128` (`RIP-289` parent).
  - `Character::InitiateMountHorsePackage` (`src/Oblivion/AI/Character.cpp:2023-2024`) is tracked in `PKT-w81c6a-03` (`RIP-289` sibling).
  - All other `GetCharController()` callers in `MobileObject.cpp` (`:632`, `:1103`, `:1191`, `:1201`, `:1212`) are properly null-checked.
- **Sink Call-Site Siblings:** `bhkCharacterController.cpp:911` (`InitFrontBack`) also loads `hkShapePhantom* pp = phkObject ? ... : 0;` (audit in BSHavok wave).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- For Path B (`MobileObject::Move:855-866`), `iHavokSkipFrameCountTEST:Havok` defaults to `0`, so default-INI vanilla sessions do not enter lines `847-870`; however, it is a live `INISettingCollection` setting exposed to `Oblivion.ini` and `SetINISetting` (and matches `RIP-289` explicitly).
- For Path A (`MobileObject::MoveHavok:653`), `bhkCharacterController::Init` normally allocates `phkObject` and its `hkShapePhantom` on construction; `phkObject == nullptr` requires either a controller constructed with incomplete/failed `Init` or post-load/detached state (same risk profile already adjudicated `HIGH` in `S-124`).

---
