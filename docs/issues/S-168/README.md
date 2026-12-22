# S-168: HighProcess::UpdateHealthBar and ~HighProcess mutate live world NiNode::m_kChildren without RenderThreadTouch and omit GetParent() null check on fade-out

| Field | Value |
|---|---|
| **ID** | `S-168` |
| **Domain** | Game Issue (`viblivion`) / `Rendering / Vulkan / Shader` |
| **Rule / Axes** | `PB-008` (`CONCURRENCY_LOCKFREE`, `RENDER_RESOURCE`, `RAW_PTR_LIFETIME`) |
| **Severity** | `MEDIUM` |
| **PR Relation** | `OVERLAPS_OPEN_PR(#115)_STILL_PRESENT` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
When `bHealthBarShowing=1` is enabled (`src/Oblivion/AI/Actor.cpp:10740`), `HighProcess::UpdateHealthBar` (`src/Oblivion/AI/HighProcess.cpp:5028, 5047`) attaches and detaches `spHealthBarNode` (`NiBillboardNode`) directly on the live world `apActor->Get3D()` `NiNode` during main-thread AI updates without calling `RenderThreadTouch(...)`, and `HighProcess::~HighProcess` (`HighProcess.cpp:7795`) similarly calls `DetachChild` without `RenderThreadTouch`. Because `NiNode::AttachChild` and `NiNode::DetachChild` (`src/Gamebryo2.0/CORELIBS/NiMain/NiNode.cpp:216-230`) mutate/reallocate `m_kChildren` without synchronization while async `RenderThread` concurrently traverses the world scenegraph, `RenderThread` can UAF freed `m_kChildren.m_pBase` slabs or the freed `NiBillboardNode`. In addition, `UpdateHealthBar` (`HighProcess.cpp:5028`) omits the `if (this->spHealthBarNode->GetParent())` null check present in `~HighProcess` (`HighProcess.cpp:7794`). Open PR `#115` (`gnarlyman/viblivion#16`) guards `HighProcess::UpdateWadingWater` but leaves both health-bar sites unguarded.

## Chronological Witness (`T0..Tk`)
- **T0 (`src/Oblivion/AI/Actor.cpp:10740`):** `bHealthBarShowing=1` enables `GetShowHealthBar()` for damaged non-player `HighProcess` actors in frustum.
- **T1 (`src/Oblivion/AI/HighProcess.cpp:5047`):** `UpdateHealthBar` calls `((NiNode*)apActor->Get3D())->AttachChild(spHealthBarNode, true)` without `RenderThreadTouch` while `RenderThread` culls the world scenegraph.
- **T2 (`src/Oblivion/AI/HighProcess.cpp:5028, 7795`, `NiNode.cpp:224`):** Fade-out completion (`:5028`, also lacking `GetParent()` null guard) or `~HighProcess` (`:7795`) calls `DetachChild` (`m_kChildren.RemoveAt(i)`) without `RenderThreadTouch` and drops `spHealthBarNode = 0`.
- **T3:** Concurrent `RenderThread` traversal reads freed `m_pBase` / `NiBillboardNode` (or `:5028` faults on null `GetParent()`), crashing with `0xC0000005`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Launch `Oblivion64.exe` (with `--guard-heap 1` and affinity `0x3` in QA) at uncapped FPS in an NPC-dense cell (`coc ICMarketDistrict`).
2. Run console `SetINI "bHealthBarShowing:GamePlay" 1` and `SetINI "fHealthBarFadeOutSpeed:GamePlay" 0.05`.
3. Damage 10-15 visible NPCs (`ModAV health -5`) and rapidly cycle `ModAV health 5` / `ModAV health -5` and `Reset3DState` while panning the camera for 60s.
- **Confirming Oracle:** `0xC0000005` AV on `RenderThread` reading freed `m_kChildren` / `NiBillboardNode` or main-thread null deref at `HighProcess.cpp:5028`.
- **Falsifying Oracle:** 0 crashes across 10 runs with proven render synchronization.

## Proposed Fix & Ripple Surface
Synchronize `AttachChild` / `DetachChild` in `HighProcess::UpdateHealthBar` (`5028`, `5047`) and `HighProcess::~HighProcess` (`7795`) with `RenderThreadTouch(...)`, add `if (this->spHealthBarNode->GetParent())` before `DetachChild` at `HighProcess.cpp:5028`, and coordinate with open PR `#115`.

- **Audit Unit / Packet:** `AU-1C-4-3` / `PKT-w81c4hpb-11` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
