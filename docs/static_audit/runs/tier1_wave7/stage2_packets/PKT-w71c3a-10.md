## EVIDENCE_PACKET: PKT-w71c3a-10

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c3a-10`
- **Source Lead(s):** `L-w7-1c3a-15` (narrowed to the provably reachable null deref in `IsActorFollowingEscortingPlayer`)
- **Rule / Axes / Severity:** `PB-012` | `RAW_PTR_LIFETIME` | `HIGH`
- **Target Symbol & Exact `81c0ecd` Lines:** `PlayerCharacter::IsActorFollowingEscortingPlayer` (`src/Oblivion/AI/PlayerCharacter.cpp:1143-1174`), caller `ProcessLists::MoveActorsToJailMarker` (`src/Oblivion/AI/ProcessLists.cpp:3363`), `TESPackage::GetPackType` (`src/TESShared/Package.h:279`)
- **Line Shifts vs Stage-1:** `1143-1174` (Stage-1 `1134-1165`; null deref is at line `1162`, Stage-1 `1158`).
- **Open PR / Dedup Status:** `NONE`.

### (2) Defect Claim & Violated Invariant
In `PlayerCharacter::IsActorFollowingEscortingPlayer(Actor* apActor, bool bAll)` (`:1143-1174`), when `bAll == true` (called from `ProcessLists::MoveActorsToJailMarker` at `ProcessLists.cpp:3363` over every actor across all 4 process lists whenever the player goes to jail or leaves jail):
- Line `1158`: `if (!pPack || pPack->GetLocationReference(apActor) != pPlayer)` explicitly enters the `if` body when `pPack == nullptr`.
- Line `1160`: `if (pref != pPlayer && (PlayerCharacter*)apActor->GetCurrentAIProcess()->GetTarget() != pPlayer) return false;` — if the packageless actor has `GetCurrentAIProcess()->GetTarget() == pPlayer` (e.g., an actor/guard targeting or greeting/attacking the player while `GetPackageSetAsPcurrent() == nullptr`), this `return false` is **not** taken.
- Line `1162`: Execution falls straight into `if (pPack->GetPackType() == 9)` (`TESShared/Package.h:279`: `return (PTYPE)PackData.cPackType;`), unconditionally dereferencing `pPack == nullptr` -> **deterministic `0xC0000005` null read AV**!

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\` @ `81c0ecd`)
```cpp
// src/Oblivion/AI/PlayerCharacter.cpp:1143-1174 (PlayerCharacter::IsActorFollowingEscortingPlayer)
bool PlayerCharacter::IsActorFollowingEscortingPlayer(Actor* apActor, bool bAll)
{
    if (apActor->IsDead(false) || apActor->GetDisabled() || apActor->IsParalyzed()
        || apActor->IsRestrained())
        return false;
    apActor->GetCurrentAIProcess()->CheckforNewPackage(apActor, true);
    TESPackage* pPack = apActor->GetPackageSetAsPcurrent();
    if (bAll)
    {
        TESObjectREFR* pref = 0;
        if (pPack && pPack->GetPackageTarget())
        {
            pref = pPack->GetPackageTarget()->GetTargReference();
            if (!pref)
            {
                TESForm* pobject = pPack->GetPackageTarget()->GetTargObject();
                if (pobject && pobject == pPlayer->GetObjectReference())
                    pref = pPlayer;
            }
        }
        if (!pPack || pPack->GetLocationReference(apActor) != pPlayer)
        {
            if (pref != pPlayer && (PlayerCharacter*)apActor->GetCurrentAIProcess()->GetTarget() != pPlayer)
                return false;
            if (pPack->GetPackType() == 9)
                return false;
        }
        if (pref != pPlayer)
            return true;
    }
    ...

// src/Oblivion/AI/ProcessLists.cpp:3350-3368 (ProcessLists::MoveActorsToJailMarker — sole bAll=1 caller)
        while (plist && plist->GetItem())
        {
            Actor* pactor = 0;
            if (plist->GetItem()->IsActor())
                pactor = (Actor*)plist->GetItem();
            plist = plist->m_pkNext;
            if (!pactor)
                continue;
            if (pPlayer->IsActorFollowingEscortingPlayer(pactor, 1) && pInsideprison)
            {
                pactor->WaitforPlayerAtJailMarker(pInsideprison, abSetWaiting);
                ...

// src/TESShared/Package.h:279
    PTYPE GetPackType() { return (PTYPE)PackData.cPackType; }
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`IsActorFollowingEscortingPlayer` line 1148 (`apActor->GetCurrentAIProcess()`):** Caller-guarded (`ProcessLists.cpp:893, 3363` iterate process lists where actors own a process).
- **Other 3 helpers in `L-w7-1c3a-15` excluded per `FP-004`:**
  - `AddConflictingObject` (`:699-717`): Sole caller `TES.cpp:3830` runs inside `if (pObj)` immediately after `Set3DSimple`/`Load3D`, guaranteeing non-null `apRef->Get3D()`.
  - `SetControlsDisabled` (`:1414-1444`) & `UpdateRefLight` (`:1237-1247`): `ClearProcessItems` (`Actor.cpp:10290`) preserves `pCharController`, and `UpdateRefLight` only enters the branches when `m_Extra.GetLight()` matches an active 1st/3rd-person torch light on a loaded player.
- **Line `1162` (`pPack->GetPackType()`):** Directly contradicts the explicit `!pPack` condition 4 lines above (`:1158`) and has NO caller or callee guard preventing `pPack == nullptr` while `GetTarget() == pPlayer`.

### (5) Minimal Stage-4 Runtime Repro Sketch
1. Launch `Oblivion64.exe` from any exterior save near a guard / city (e.g., Imperial City Market District).
2. Spawn a packageless NPC/creature (`player.placeatme <actor_without_packages> 1`, e.g., a generic bandit/creature with empty package list) and make it target the player (`startcombat player` so `pCurrentProcess->GetTarget() == pPlayer`, while `GetPackageSetAsPcurrent() == nullptr`).
3. Commit a minor crime (or `player.setcrimegold 40`) and surrender to a guard -> "Go to Jail" (invoking `ProcessLists::MoveActorsToJailMarker` -> `IsActorFollowingEscortingPlayer(pactor, 1)`).
4. **Expected failure:** Deterministic `0xC0000005` null read AV at `PlayerCharacter::IsActorFollowingEscortingPlayer:1162` (`pPack->GetPackType()`).
