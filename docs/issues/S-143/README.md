# S-Issue: `PlayerCharacter::Resurrect` Violates `HighProcess` Lifetime Contract and Leaks `CameraCaster` Havok Phantoms

- **Classification:** Game Issue - Console/Script Dispatch & AI/Combat/Physics (Vanilla-inherited C++ teardown/lifetime bug)
- **Severity:** MEDIUM | **Rule:** `PB-002` (`TEARDOWN_ORDER`, `RAW_PTR_LIFETIME`) | **PR Relation:** `NONE`

## Root Cause
1. `PlayerCharacter::Resurrect` (`PlayerCharacter.cpp:1576-1582`) runs `delete pCurrentProcess;` while `pPlayer->pCurrentProcess == this`, tripping `HighProcess::~HighProcess` (`HighProcess.cpp:7790-7791`: `"Don't kill the PlayerCharacter HighProcess until we exit the game. The game will now crash."`), and installs a blank `HighProcess` copied from a fresh `LowProcess`, wiping `pWeapon`/`pTorch`/`pAmmo`/`pShield`/`pLightingProperty` out of sync with `ExtraWorn`.
2. Lines `1590-1597` overwrite `this->pCameraCaster` with `new CameraCaster(...)` (or `0`) without `Remove()` / `delete`, leaking `CameraCaster` and leaving two active `bhkSimpleShapePhantom` instances orphaned in `bhkWorld` mid-session on every call.

## Standalone Repro (`Oblivion64.exe`)
- From any save or new game (zero `.esp`) in `Oblivion64.exe`, equip a weapon/torch, open the console, and run `player.resurrect` -> triggers the `HighProcess` fatal warning, desynchronizes equipped process/lighting state, and leaks two active `bhkSimpleShapePhantom`s in `bhkWorld` per call.

## Proposed Fix
Cleanly `Remove()` and `delete` any existing `pCameraCaster` before reinitializing `CameraCaster`, and reset/re-sync the player's existing `HighProcess` via `Actor::Resurrect` rather than deleting `pPlayer->pCurrentProcess` while attached.

- **Audit Unit / Packet:** `AU-1C-3-1` / `PKT-w71c3a-09` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
