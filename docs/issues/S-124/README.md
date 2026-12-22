# S-Issue: Null `hkWorldObject::getWorld()` Dereference, Horse/Rider `this` Swap & Unguarded `GetCurrentAmmo(1)` in `Actor::FinishInitLoadGame`

- **Classification:** Game Issue — Save/Load, Havok 64-bit & Vanilla decompilation discrepancy (`PB-012` `RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`)
- **Severity:** HIGH (`0xC0000005` on save load & mounted state corruption)

## Root Cause
In `Actor::FinishInitLoadGame` (`src/Oblivion/AI/Actor.cpp`):
1. **Line `:5730`:** `(ahkWorld*)(hkObject ? hkObject->getShapePhantom() : 0)->getWorld()` chains `hkWorldObject::getWorld()` (`{ return m_world; }`, no `if (this)` check) directly onto `: 0`, guaranteeing a `0xC0000005` null dereference whenever `hkObject == nullptr` or `getShapePhantom() == nullptr`.
2. **Line `:5716`:** `riderProcess->SetSitSleepState(this, ...)` passes `this` (the horse) instead of `prider` (the owner of `riderProcess`).
3. **Line `:5835`:** `pCurrentProcess->GetCurrentAmmo(1)->GetItemChangeObject()` dereferences `GetCurrentAmmo(1)` without a null guard when restoring `ANIM_ACTION_ATTACK_BOW_ARROW_ATTACHED`.

## Standalone Reproduction (`Oblivion64.exe`)
1. **Mounted path (zero mods):** Mount a horse (or encounter a mounted Legion Forester and enter an interior cell so its Havok controller unloads), save, and load the save in `Oblivion64.exe`.
2. **Drawn-bow path:** Draw a bow with an `.esp` arrow (or remove equipped arrows mid-draw via console), save while arrow is attached, remove the `.esp`, and load the save in `Oblivion64.exe`.

- **Audit Unit / Packet:** `AU-1C-2-1` / `PKT-w71c2a-04` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **PR Relation:** `NONE`
