# S-40: `AttachDistant3DTask` Races `BackgroundCloneThread` on `pRef->m_spData3D` and Survives `QueuedReference::Attach` / `CancelAllFiles` (`TESObjectREFR*` UAF)

| Field | Value |
|---|---|
| **ID** | `S-40` |
| **Domain** | Game Issue (`viblivion`) / Concurrency & Scenegraph Lifetime |
| **Rule / Axes** | `PB-008` (`CONCURRENCY_LOCKFREE`, `RAW_PTR_LIFETIME`, `RENDER_RESOURCE`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 verification** |

## Summary & Static Proof
When `ExteriorCellLoaderTask` queues a VWD reference off-thread, `QueuedReference::AttachDistant3D` (`ModelLoader.cpp:3055-3057`) pushes `AttachDistant3DTask(pRef, apNode)` (raw `TESObjectREFR* pRef`) to `pAttachDistant3DTaskQueue`. (1) When child NIFs complete before `UpdateAttachDistant3DQueue` runs, `QueuedReference::CheckFinished` (`line 3463`) dispatches `QueuedReference` to `BackgroundCloneThread`, which writes `pRef->m_spData3D` (`TESObjectREFR.cpp:3823`) concurrently with Main-Thread `AttachDistant3DTask::PostProcess` (`ModelLoader.cpp:3018-3020`). (2) Neither `QueuedReference::Attach` (`lines 3063-3075`) nor `ModelLoader::CancelAllFiles` (`lines 7147-7176`) cancels `spAttachDistant3DTask` or clears `pAttachDistant3DTaskQueue`, leaving uncanceled tasks whose `PostProcess()` dereferences freed `pRef` after `pcb` or `LoadGame`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Run `Oblivion64.exe --guard-heap 1` across rapid exterior VWD streaming (`coc ICWaterfront01` / `AnvilExterior01`) interleaved with `coc TestingHall` + `pcb` and `load`.
- **Confirming Oracle:** `0xC0000005` AV in `AttachDistant3DTask::PostProcess` or `NiPointer<NiAVObject>::operator=`.

- **Audit Unit / Packet:** `AU-0-1-1` / `PKT-au011-04` (`origin/main` @ `81c0ecd`, Tier-0 direct `Gemini Carbon (High)`, Playbook `v1.3`)
