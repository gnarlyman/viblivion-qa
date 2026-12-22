# S-50: `Main::DisplayDebugText` (`sdt 14..23`) Walks `NiTexture::GetListHead()` Without `ms_kTextureListCriticalSection` or RefCount Retention

- **Domain:** Game Issue -> Concurrency / Use-After-Free (`PB-008`)
- **Severity:** HIGH
- **Location:** `src/Oblivion/Misc/Main.cpp:2401-2449`

## Root Cause
Unlike `Main::ReloadFileTextures()` (`Main.cpp:6757-6761`), which acquires `NiTexture::ms_kTextureListCriticalSection`, skips textures with `GetRefCount() == 0` (already being destroyed on another thread), and holds `NiPointer<NiTexture>`, `Main::DisplayDebugText()` (`case 14..23`) traverses `NiTexture::GetListHead() -> GetListNext()` unlocked and caches raw `NiTexture*` pointers in `apTextures[200]` while `IOManager` background threads concurrently allocate and destroy `NiSourceTexture` instances.

## Proposed Fix
Acquire `NiTexture::ms_kTextureListCriticalSection` during list traversal in `DisplayDebugText()` `case 14..23`, skip any `NiTexture` with `GetRefCount() == 0`, and store `NiPointer<NiTexture>` in `apTextures` until formatting completes.

- **Audit Unit / Packet:** `AU-0-3-2` / `PKT-au032-04` (`origin/main` @ `81c0ecd`, Tier-0 direct `Gemini Carbon (High)`, Playbook `v1.3`)
- **PR Relation:** `NONE`
- **Status:** **OPEN_REPRO_DEFERRED** — 1 attempt (`vib_run_13843`, `--guard-heap 1`, 97 steps, `99.61 s`, exited `0` cleanly); multi-thread race likely needs 2-core affinity `0x3` + sustained streaming.
