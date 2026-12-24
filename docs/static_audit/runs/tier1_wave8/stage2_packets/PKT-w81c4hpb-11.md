## EVIDENCE_PACKET: PKT-w81c4hpb-11

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4hpb-11`
- **Merged Stage-1 Leads:** `["w8_1c4_hpb-L13"]`
- **Playbook Rule & Axes:** `PB-008` (`CONCURRENCY_LOCKFREE`, `RENDER_RESOURCE`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/HighProcess.cpp:7792-7796` (`HighProcess::~HighProcess`) & `src/Oblivion/AI/HighProcess.cpp:5028, 5047` (`HighProcess::UpdateHealthBar`)
- **Impact Class:** `DATA_RACE_CRASH`
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#115, gnarlyman/viblivion#16)_STILL_PRESENT` *(PR `#16` adds `RenderThreadTouch(RT_TOUCH_GRASS_WATER)` to `HighProcess::UpdateWadingWater:2354` but does NOT guard `UpdateHealthBar` or `~HighProcess`. Also distinct from `S-143` / `RIP-351`, which tracks `PlayerCharacter::Resurrect` destroying live player `HighProcess`; note `~HighProcess:7809` `pDetectedActorList` null-deref sub-claim is refuted by unconditional allocation at `HighProcess.cpp:429`.)*

### Block 2: Defect Claim & Violated Engine Invariant
In `Oblivion64.exe` (`VIBLIVION` with async `RenderThread`), main-thread AI ticks (`UpdateProcessLists`) run concurrently with `RenderThread` culling and drawing the previous frame's world scenegraph; main-thread mutations to live world `NiNode::m_kChildren` arrays must call `RenderThreadTouch(...)` first (as `HighProcess::UpdateWadingWater:2358` does). When `Oblivion.ini` enables `bHealthBarShowing=1` (`Actor.cpp:10740, 15735`), `HighProcess::UpdateHealthBar` (`5028, 5047`) attaches/detaches `spHealthBarNode` on `apActor->Get3D()` and `HighProcess::~HighProcess` (`7795`) detaches `spHealthBarNode` from its parent `NiNode`, calling `NiNode::AttachChild` / `NiNode::DetachChild` (`NiNode.cpp:172-230`, no internal lock or `RenderThreadTouch`). Concurrent `RenderThread` traversal of the actor's `m_kChildren` array races `RemoveAt`/reallocation, risking `0xC0000005` UAF/crash.

### Block 3: Verbatim Primary & Multi-Hop Code Slices
```cpp
// src/Oblivion/AI/Actor.cpp:10735-10748
bool Actor::GetShowHealthBar()
{
    bool bflag = false;
    if (this == pPlayer)
        return false;
    if (!bHealthBarShowing.uValue.b || GetHealth() >= (SInt32)GetActorBase(false)->GetHealth())
        return false;
    {
    {
    if (!IsDead(false) && pCurrentProcess && !pCurrentProcess->GetProcessLevel())
    {
    NiCamera* pcam = Main::spWorldRoot->GetCamera();
    NiNode* pp = (NiNode*)NiObject::DynamicCast(&NiNode::ms_RTTI, Get3D());
```
```cpp
// src/Oblivion/AI/HighProcess.cpp:5016-5048 (UpdateHealthBar)
void HighProcess::UpdateHealthBar(Actor* apActor)
{
    fActorHealthPercentage = (float)(apActor->GetHealth() / (SInt32)apActor->GetActorBase(false)->GetHealth());
    bool bshowHealthBar = apActor->GetShowHealthBar();
    if (!bshowHealthBar)
    {
        if (!spHealthBarNode)
            return;
        float fdelta = fHealthBarAlphaValue - appTimer.GetSeconds() / fHealthBarFadeOutSpeed.uValue.f;
        fHealthBarAlphaValue = fdelta;
        if (fdelta < 0.0f)
        {
            this->spHealthBarNode->GetParent()->DetachChild(this->spHealthBarNode);
            spHealthBarNode = 0;
            return;
        }
    }
    else
    {
        this->fHealthBarAlphaValue += appTimer.GetSeconds() / fHealthBarFadeOutSpeed.uValue.f;
        if (this->fHealthBarAlphaValue > 1.0f)
            this->fHealthBarAlphaValue = 1.0f;
        if (!spHealthBarNode)
        {
            if (!apActor->Get3D())
                return;
            spHealthBarNode = new NiBillboardNode();
            spHealthBarNode->m_kLocal.m_Rotate.MakeRotation(1.5707964f, 1.0f, 0.0f, 0.0f);
            float z = (float)(apActor->GetHeight() + 2.0);
            spHealthBarNode->SetTranslate(NiPoint3(0.0f, 0.0f, z));
            spHealthBarNode->SetName("HealthBar");
            ((NiNode*)apActor->Get3D())->AttachChild(spHealthBarNode, true);
```
```cpp
// src/Oblivion/AI/HighProcess.cpp:7787-7797 (~HighProcess)
HighProcess::~HighProcess()
{
    BaseProcess* playerProcess = pPlayer->GetCurrentAIProcess();
    if (playerProcess == this && !pDataHandler->GetClearingData())
        Warning("Don't kill the PlayerCharacter HighProcess until we exit the game. The game will now crash.");
    if (spHealthBarNode)
    {
        if (this->spHealthBarNode->GetParent())
            spHealthBarNode->GetParent()->DetachChild(spHealthBarNode);
        spHealthBarNode = 0;
    }
```
```cpp
// src/Gamebryo2.0/CORELIBS/NiMain/NiNode.cpp:216-230 (No RenderThreadTouch or lock)
NiPointer<NiAVObject> NiNode::DetachChild(NiAVObject* pkChild)
{
    for (unsigned int i = 0; i < m_kChildren.GetSize(); i++)
    {
        NiPointer<NiAVObject> spChild(m_kChildren.m_pBase[i]);
        if (spChild && spChild == pkChild)
        {
            spChild->DetachParent();
            m_kChildren.RemoveAt(i);
            return spChild;
        }
    }

    return 0;
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| INI Gate | `Actor::GetShowHealthBar` (`Actor.cpp:10740`) & `Actor.cpp:15735` | `bHealthBarShowing` | Enabled whenever `bHealthBarShowing=1` in `Oblivion.ini`. |
| Main-Thread Mutator 1 | `HighProcess::UpdateHealthBar` (`HighProcess.cpp:5028, 5047`) | `NO` | Calls `AttachChild` / `DetachChild` on live `apActor->Get3D()` without `RenderThreadTouch` (plus line `5028` omits `if (GetParent())` null check!). |
| Main-Thread Mutator 2 | `HighProcess::~HighProcess` (`HighProcess.cpp:7795`) | `NO` | Calls `spHealthBarNode->GetParent()->DetachChild(spHealthBarNode)` during process demotion/teardown without `RenderThreadTouch`. |
| Concurrent Reader | `RenderThread` world cull/draw | Unlocked | Walks actor `NiNode::m_kChildren` concurrently with main-thread `UpdateProcessLists` (confirmed by `HighProcess.cpp:2358` needing `RenderThreadTouch(RT_TOUCH_GRASS_WATER)`). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** User sets `bHealthBarShowing=1` in `Oblivion.ini` and runs `Oblivion64.exe` with async `RenderThread` enabled at high FPS.
- **T1:** A damaged `HighProcess` NPC is in the camera frustum within 700 units; `UpdateHealthBar` (`5047`) attaches `spHealthBarNode` to `apActor->Get3D()`, potentially reallocating `m_kChildren.m_pBase` while `RenderThread` culls the actor's `NiNode`.
- **T2:** When the NPC heals/dies/leaves frustum (`5028`) or demotes/disables (`~HighProcess:7795`), `DetachChild` mutates `m_kChildren` and drops the last refcount on `spHealthBarNode` (deleting it) while `RenderThread` traverses `m_kChildren` -> `0xC0000005` UAF under `--guard-heap 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `S-53` (`ShadowSceneNode::AddLight`), `S-54` (`FpsUnlock::DrawStats` mutating `m_kChildren` without `RenderThreadTouch`); `HighProcess.cpp:5028` also lacks the `if (this->spHealthBarNode->GetParent())` null guard present at `7794`.
- **Sink Call-Site Siblings:** `HighProcess::UpdateWadingWater` (`HighProcess.cpp:2358`) already has `RenderThreadTouch(RT_TOUCH_GRASS_WATER)` on `origin/main` / PR `#16`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- `bHealthBarShowing` defaults to `0` in vanilla `Oblivion.ini` (so default-INI sessions never allocate `spHealthBarNode`), and `Actor::MovetoMiddleHigh` / `~Actor` may call `RenderThreadTouch` higher up on some teardown paths—though `UpdateHealthBar` (`5028, 5047`) runs directly inside the normal HighProcess AI update tick while `RenderThread` is actively drawing the world scenegraph. Stage-3 should weigh severity accordingly (MEDIUM due to non-default INI gate `bHealthBarShowing=1`).
