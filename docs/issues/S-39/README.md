# S-39: `QueuedCharacter::Attach` Executes Head/Helmet Attachment After `QueuedReference::Attach` Skips Unloaded/Disabled NPCs (Null `pBiped` Crash & Raw `object[1].pPartClone` UAF)

| Field | Value |
|---|---|
| **ID** | `S-39` |
| **Domain** | Game Issue (`viblivion`) / Scenegraph & Raw Pointer Lifetime |
| **Rule / Axes** | `PB-001` (`RAW_PTR_LIFETIME`, `RENDER_RESOURCE`, `CONCURRENCY_LOCKFREE`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 verification** |

## Summary & Static Proof
In `ModelLoader.cpp:3063-3089`, `QueuedReference::Attach()` skips `tes->AttachModel` whenever the reference is disabled, deleted, or its parent cell is not currently in the loaded grid (`!tes->IsCellLoaded(pObjRef->GetParentCell(), false)` — routine for `ExteriorCellLoaderTask` buffered cells). However, `QueuedCharacter::Attach()` (`lines 3085-3088`) unconditionally calls `spQueuedHead->Attach(pRef, ((Character*)pRef)->pBiped)` and `spQueuedHelmet->QueuedHelmet::PostProcess()`. If `BackgroundClone` also skipped `Load3D` due to `!IsCellLoaded`, `pBiped` is `nullptr` and `QueuedHead::Attach` (`TESNPC.cpp:1892`) immediately faults (`0xC0000005`). If `pBiped` exists with `root == nullptr`, `BipedAnim::AttachHelmet` (`BipedAnim.cpp:1598, 1833`) stores unparented `spClonedHelmetNode` (`m_uiRefCount == 1`) into raw `object[1].pPartClone` (and leaks `pModel->IncRefCount()`), which frees immediately when `QueuedCharacter` drops at `IOManager.cpp:1046`, leaving `object[1].pPartClone` dangling.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Run `Oblivion64.exe --guard-heap 1`, stream exterior buffer cells via normal movement near `WeynonPrioryExterior01` / `SkingradExterior01` or rapidly hop `coc ICMarketDistrict01` -> `coc TestingHall` -> `pcb`.
- **Confirming Oracle:** `0xC0000005` AV in `QueuedHead::Attach` (`TESNPC.cpp:1892`) or `BipedAnim::RemovePart` (`BipedAnim.cpp:548`).

- **Audit Unit / Packet:** `AU-0-1-1` / `PKT-au011-03` (`origin/main` @ `81c0ecd`, Tier-0 direct `Gemini Carbon (High)`, Playbook `v1.3`)
