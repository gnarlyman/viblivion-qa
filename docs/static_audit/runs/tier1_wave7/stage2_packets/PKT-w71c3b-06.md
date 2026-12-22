## EVIDENCE_PACKET: PKT-w71c3b-06

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c3b-06`
- **Source Leads:** `L-w7-1c3b-12`
- **Audit Unit / Slice:** `AU-1C-3-2` / `AU-1C-3b` (`origin/main` @ `81c0ecd`)
- **Primary File / Symbol:** `src/Oblivion/AI/PlayerCharacter.cpp:10883,10886` (`PlayerCharacter::UpdateCamera`), `:8808-8809` (`PlayerCharacter::UpdateChaseCamera`)
- **Rule / Invariant Axes / Severity:** `PB-012` | `RAW_PTR_LIFETIME` | **`HIGH`**
- **PR Relation:** `OVERLAPS_OPEN_PR(#115, gnarlyman/viblivion#16)_STILL_PRESENT` (PR #115 / fork#16 modifies both `UpdateChaseCamera` and `UpdateCamera` without adding null guards on `p1stPersonCamera` or `pCameraCaster`)
- **Dedup Check (`G-154..G-183`, `S-1..S-108`):** Distinct from all `G-*` / `S-*` (and distinct from `AU-1C-3a:L-w7-1c3a-14` which covers `Load3D:2234`).

### (2) Defect Claim & Violated Invariant
- Two dereference-before-null-check / inconsistent-null-guard defects in player camera updates:
  1. **`UpdateCamera:10883,10886` (`p1stPersonCamera->GetRotate()` before `if (p1stPersonCamera)` at `10889`):** In 1st person outside dialogue (`!b3rdPerson && !bVanityMode && !binDialogue`), lines `10883` and `10886` unconditionally dereference `p1stPersonCamera->GetRotate()` immediately before the explicit `if (p1stPersonCamera)` check at line `10889` (and line `10891-10893` also leaves `pBiped`, `p3rdPersonCamera`, and `Character::Get3D()` unchecked). `p1stPersonCamera` is legitimately `nullptr` both (a) at Main Menu / after Exit-to-Main-Menu (`Main.cpp:5286` -> `PlayerCharacter::Set3D(0)` at `1037`, reachable via console `save` -> `TakeSaveGameScreenShot` -> `Main.cpp:4005` `pPlayer->UpdateCamera(0)`), and (b) after OBSE `SetPlayerSkeletonPath` (`OBSE/Commands_Player.cpp:170`) assigns `p1stPersonCamera = (NiNode*)firstPerson->GetObjectByName("Camera01")` on a custom skeleton missing `Camera01`.
  2. **`UpdateChaseCamera:8808-8809` (`this->pCameraCaster->KeepOutOfCharacter(...)` without `if (pCameraCaster)`):** `PlayerCharacter::PlayerCharacter():4465` and `PlayerCharacter::Resurrect():1595` explicitly assign `this->pCameraCaster = 0;` when `GetCharController() == nullptr`. `Setup3rdPersonCameraCaster:6103`, `UpdateChaseCamera:8762`, and `UpdateCamera:10903` all guard `if (pCameraCaster)`, yet lines `8808-8809` unconditionally dereference `this->pCameraCaster->KeepOutOfCharacter(...)`. Moreover, `CameraCaster::KeepOutOfCharacter` (`CameraCaster.cpp:568-571`) itself unconditionally dereferences `(apController && apController->phkObject ? ...->getShapePhantom() : 0)->getCollidable()` when `pcharController` or `phorse->GetCharController()` is null!

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
```cpp
// src/Oblivion/AI/PlayerCharacter.cpp:10877-10895 (PlayerCharacter::UpdateCamera)
    if (!b3rdPerson && !bVanityMode)
    {
        cameraRot.MakeZRotation(g_fCameraHeading);
        rotMod.MakeXRotation(fLooking);
        cameraRot = cameraRot * rotMod;
        bool binDialogue = IsInDialoguewithPlayer();
        float fLook = binDialogue ? 0.0f : p1stPersonCamera->GetRotate().GetEntry(1, 0);
        rotMod.MakeZRotation(-fLook * 3.1415927410125732 * 0.5);
        cameraRot = cameraRot * rotMod;
        fLook = binDialogue ? 0.0f : p1stPersonCamera->GetRotate().GetEntry(1, 1);
        rotMod.MakeXRotation(fLook * 3.1415927410125732 * 0.5);
        cameraRot = cameraRot * rotMod;
        if (p1stPersonCamera)
            currentPos = p1stPersonCamera->GetWorldTranslate();
        float fblendValue = ((MiddleHighProcess*)pCurrentProcess)->GetAnimation()->GetSmallestHavokBlendValue(pBiped->GetParentBone(BIPED_BONE_HEAD));
        if (fblendValue < 1.0f)
        {
            NiPoint3 posDelta = p3rdPersonCamera->GetWorldTranslate() - currentPos;

// src/Oblivion/AI/PlayerCharacter.cpp:1022-1041 (Set3D(0) sets p1stPersonCamera = 0)
    if (!apObject)
    {
        ...
        p1stPersonCamera = 0;
        p3rdPersonCamera = 0;
        p1stPersonBip = 0;

// src/Oblivion/Misc/Main.cpp:4005 (TakeSaveGameScreenShot calls UpdateCamera(0))
    pPlayer->UpdateCamera(0);

// src/OBSE/Commands_Player.cpp:169-170 (Cmd_SetPlayerSkeletonPath_Execute)
    p3rdPersonCamera = newNode->GetObjectByName("Camera01");
    if (NiAVObject* firstPerson = pc->Get3D(true))
        p1stPersonCamera = (NiNode*)firstPerson->GetObjectByName("Camera01");

// src/Oblivion/AI/PlayerCharacter.cpp:8762, 8794-8814 (UpdateChaseCamera)
    if (pCameraCaster)
    { ... }
    ...
    if (!Tile::GetMenuByClass(Interface::eRaceSexMenu))
    {
        bhkCharacterController* pcharController = GetCharController();
        ...
        if (this->pCameraCaster->KeepOutOfCharacter(pcharController, toPos, fCameraCasterSize.uValue.f, fDrop)
            || (phorse && this->pCameraCaster->KeepOutOfCharacter(phorse->GetCharController(), toPos, 3.0f, 0.0f)))
        {
            if (!bTemp3rdPerson)
                bFadeOut = true;
        }
    }

// src/Oblivion/AI/PlayerCharacter.cpp:1588-1595 (Resurrect can null pCameraCaster)
    bhkCharacterController* pcon = GetCharController();
    if (pcon)
    { ... pCameraCaster = new CameraCaster(8.0f, kFilter.GetGroup()); }
    else
        this->pCameraCaster = 0;

// src/TESShared/Havok/CameraCaster.cpp:568-571 (callee null deref on null apController)
    const hkCdBody* pBodyB = (const hkCdBody*)(apController && apController->phkObject
        ? static_cast<hkCharacterProxy*>(apController->GethkObject())->getShapePhantom() : 0)->getCollidable();
    hkWorld* pWorld = (apController && apController->phkObject
        ? static_cast<hkCharacterProxy*>(apController->GethkObject())->getShapePhantom() : 0)->getWorld();
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- `VideoMenu.cpp:1439-1440` DOES guard MainMenu (`if (InterfaceManager::Instance(false, false)->GetEnterStack(0) != 0x414) pPlayer->UpdateCamera(1);`), so `VideoMenu` at Main Menu does not trigger it.
- However, `Main.cpp:4005` (`TakeSaveGameScreenShot` via console `save` at Main Menu / post-`bResetGame`), `OBSE/Commands_Player.cpp:170` (custom 1st-person skeleton without `Camera01`), and `PlayerCharacter::Resurrect:1595` (`pCameraCaster = 0`) remain genuinely reachable paths, and `UpdateCamera:10889` / `UpdateChaseCamera:8762` explicitly acknowledge nullability of these exact pointers in the same functions. None of `FP-001..FP-013` apply.

### (5) Minimal Stage-4 Runtime Repro Sketch
- **Zero-mod repro #1 (`UpdateCamera:10883`):** Launch `Oblivion64.exe` to the Main Menu (or exit to Main Menu so `Set3D(0)` nulls `p1stPersonCamera`), open console (`~`), and run `save mainmenu_test` (triggers `TakeSaveGameScreenShot` -> `Main.cpp:4005` -> `pPlayer->UpdateCamera(0)` with `p1stPersonCamera == nullptr`).
- **OBSE repro #2 (`UpdateCamera:10883`):** In 3rd person, call OBSE `SetPlayerSkeletonPath` with a valid `.nif` lacking a `Camera01` node, then toggle to 1st person.
- **Oracle:** Immediate `0xC0000005` null dereference at `PlayerCharacter::UpdateCamera` (`PlayerCharacter.cpp:10883`, `p1stPersonCamera->GetRotate()`).

---
