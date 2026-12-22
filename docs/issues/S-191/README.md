# S-191: `MobileObject::MoveHavok` null-phantom ternary `->getWorld()` dereference and `MobileObject::Move` unguarded `pcon` / `Get3D()` dereferences

| Field | Value |
|---|---|
| **ID** | `S-191` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-012` (`RAW_PTR_LIFETIME`) |
| **Severity** | `HIGH` |
| **PR Relation** | `OVERLAPS_OPEN_PR(#115)_STILL_PRESENT` (PR `#115` / `gnarlyman/viblivion#16` touch `:920-930` only) |
| **Status** | **OPEN_REPRO_DEFERRED** — `vib_run_21` (`coc ChorrolWorld` failed), `vib_run_27` (`iHavokSkipFrameCountTEST=1`, `ICMarketDistrict01` -> `ICMarketDistrictTheBestDefense` -> `RoxeyInn`, `exit=0`, `frames_run=840`); `OVERLAPS_OPEN_PR(#115)_STILL_PRESENT`. |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
1. `MobileObject::MoveHavok` (`src/Oblivion/AI/MobileObject.cpp:652-653`) evaluates `(hkObject ? hkObject->getShapePhantom() : 0)->getWorld()`, invoking `hkWorldObject::getWorld()` directly on the `: 0` null result whenever `phkObject == nullptr` or `getShapePhantom() == nullptr` (horizontal sibling of `S-124` at `Actor.cpp:5730`).
2. `MobileObject::Move` (`src/Oblivion/AI/MobileObject.cpp:847-871`) checks `if (iHavokSkipFrameCount.uValue.u)` (`iHavokSkipFrameCountTEST:Havok`) ahead of its `if (pcon && ...)` null check at `:871`, dereferencing `pcon->QSupported()` (`:855`) and `Get3D()->GetLocalTransform().m_Translate` (`:860, :866`) without guarding null `pcon` or null `Get3D()` on unloaded `MiddleHighProcess` actors (closing `RIP-289` from `S-128`).

## Chronological Witness (`T0..T2`)
- **T0 (`src/Oblivion/AI/MobileObject.cpp:116, 632, 822`):** `MoveHavok` runs on a controller with null `phkObject`/phantom, or `iHavokSkipFrameCountTEST:Havok` is set non-zero while a 3D-less `MiddleHighProcess` actor calls `MobileObject::Move`.
- **T1 (`src/Oblivion/AI/MobileObject.cpp:653`):** `(hkObject ? hkObject->getShapePhantom() : 0)->getWorld()` dereferences `nullptr`.
- **T2 (`src/Oblivion/AI/MobileObject.cpp:855, 860, 866`):** `Move` dereferences null `pcon` and/or `Get3D()->GetLocalTransform().m_Translate`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Launch `Oblivion64.exe --guard-heap 1`, load a town/exterior save with unloaded `MiddleHighProcess` NPCs moving, run `SetINISetting "iHavokSkipFrameCountTEST:Havok" 1`, and unpause for 2-5 frames.
- **Confirming Oracle:** `0xC0000005` AV in `MobileObject::Move` (`:855`, `:860`, or `:866`).
- **Falsifying Oracle:** 600+ frames of unloaded NPC movement under `iHavokSkipFrameCountTEST:Havok = 1` with zero crashes.

## Proposed Fix & Ripple Surface
- In `MobileObject::MoveHavok:652-654`, compute `hkShapePhantom* phantom = hkObject ? hkObject->getShapePhantom() : nullptr;` and guard `phantom ? (ahkWorld*)phantom->getWorld() : nullptr`.
- In `MobileObject::Move:847-870`, guard `pcon` and `Get3D()` before entering/dereferencing inside the `iHavokSkipFrameCount` block; audit `bhkCharacterController.cpp:911`.

- **Audit Unit / Packet:** `AU-1C-6-1` / `PKT-w81c6a-02` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
