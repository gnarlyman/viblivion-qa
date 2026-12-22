# S-161: HighProcess::LoadGame unswizzled pAnimSeq integer sentinel when isize == 0 and unchecked null panimation / OOB section index in LoadAnimationForReference

| Field | Value |
|---|---|
| **ID** | `S-161` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-003`, `PB-012` (`SAVELOAD_SYMMETRY`, `RAW_PTR_LIFETIME`, `BUFFER_ARITHMETIC`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` *(companion surface to `S-71` in `RestoreSavedAnimationData`)* |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`HighProcess::LoadGame` (`src/Oblivion/AI/HighProcess.cpp:4713-4722`) violates the two-phase pointer-swizzle invariant (`PB-003`):
1. **Stranded low-VA sentinel (`HighProcess.cpp:4717-4721`, `Animation.cpp:3655-3660`):** When `CHANGE_REFR_ANIMATION` is set, `HighProcess::LoadGame` reads `signed char csequenceIndex` and stores `(BSAnimGroupSequence*)(csequenceIndex + 5)` (`0x5..0x9`, or sign-extended negative VA for bytes `0x80..0xFA`) into `this->pAnimSeq`. `HighProcess::InitLoadGame` (`1964-2018`) never touches `pAnimSeq`. When `Animation::LoadAnimation` reads `isize == 0`, `QueueAnimationLoad` is skipped, permanently stranding `pAnimSeq` as `0x5..0x9` until `Actor::PickAnimations` (`Actor.cpp:14850`) dereferences `pCurrentProcess->GetAnimActionAnimSeq()->GetState()` (`0xC0000005`).
2. **Missing `if (panimation)` & section bounds check (`TESSaveLoadGame.cpp:4185-4195`):** `LoadAnimationForReference` checks `if (panimation) panimation->LoadGame(apRef);` at line `4185`, then unconditionally calls `panimation->GetCurrentSequence((ANIM_GROUP_SECTION)((char)(uiSequence - 5)))` at line `4192` when `uiSequence != 0`, crashing on null `panimation` (e.g. missing mod skeleton on load) and indexing out-of-bounds if `csequenceIndex` is outside `0..4`.

## Chronological Witness (`T0..Tk`)
- **T0 (`HighProcess.cpp:4721`):** `LoadGame` sets `pAnimSeq = (BSAnimGroupSequence*)(csequenceIndex + 5)`.
- **T1 (`Animation.cpp:3659`):** `isize == 0` skips `QueueAnimationLoad`; `InitLoadGame` leaves `pAnimSeq` unswizzled.
- **T2 (`Actor.cpp:14850` / `TESSaveLoadGame.cpp:4192`):** Either `Actor::PickAnimations` dereferences `0x5..0x9` (`0xC0000005`), or `LoadAnimationForReference` (`isize > 0` with `panimation == nullptr` or OOB `csequenceIndex`) faults at `panimation->GetCurrentSequence(...)`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Save mid-attack (`CHANGE_REFR_ANIMATION` active, `csequenceIndex` in `0..4`), test (A) boundary `.ess` with `Animation::LoadAnimation` `isize = 0` and (B) missing custom skeleton NIF on reload under `Oblivion64.exe --guard-heap 1`; verify `0xC0000005` at `Actor.cpp:14850` and `TESSaveLoadGame.cpp:4192`.

## Proposed Fix & Ripple Surface
- Validate `UInt8` `csequenceIndex < 5` in `HighProcess::LoadGame` (clearing `pAnimSeq = nullptr` otherwise), clear `HighProcess::pAnimSeq` when `Animation::LoadAnimation` reads `isize == 0` (or guard unswizzled low-sentinel values in `GetAnimActionAnimSeq()`), and guard `if (panimation && idx >= 0 && idx < 5)` in `TESSaveLoadGame::LoadAnimationForReference` (`:4191-4195`), clearing `pseq = nullptr` when `panimation == nullptr`.

- **Audit Unit / Packet:** `AU-1C-4-3` / `PKT-w81c4hpa-05` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
