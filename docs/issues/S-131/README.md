### Classification
- **Domain:** Game Issue — Vanilla engine bug (`AI/Combat/SceneGraph`, `RAW_PTR_LIFETIME`, `PB-012`)
- **PR Relation:** `NONE`

### Root Cause
In `Actor::DropAddOnObjects` (`src/Oblivion/AI/Actor.cpp:9798-9828`), both the shield branch (`:9802-9804`) and torch branch (`:9825-9827`) call `pCurrentProcess->GetShieldBone(GetBiped())` / `GetTorchBone(GetBiped())` and immediately dereference `pnode->GetWorldTranslate()` without checking `if (pnode)` (unlike the weapon branch at `:9847`). Because `Creature` inherits `TESObjectREFR::GetBiped()` returning `0` (`TESObjectREFR.cpp:6119-6122`), `MiddleHighProcess::GetShieldBone`/`GetTorchBone` (`MiddleHighProcess.cpp:340-354`) falls back to `pShieldBone`/`pTorchBone`, which `MiddleHighProcess::SetCurrentWeapon` (`MiddleHighProcess.cpp:1049-1064`) zeroes whenever `!pWeapon` (and which are also `0` when the creature skeleton lacks those bones or 3D/biped is unloaded).

### Standalone Reproduction (`Oblivion64.exe`)
1. From any save or new game in `Oblivion64.exe` (no mods), open the console and run `setgs iDeathDropWeaponChance 100`.
2. Spawn/target an unarmed `Creature` (e.g. Rat `0002370E`, or a Skeleton/Goblin with its weapon removed), add and equip an Iron Shield (`additem 0001C60B 1`, `equipitem 0001C60B`) or Torch (`0001CF27`).
3. Run `kill` -> immediate `0xC0000005` crash at `Actor.cpp:9803` (or `:9826`).

### Recommended Fix
Guard both the shield (`:9802`) and torch (`:9825`) branches in `Actor::DropAddOnObjects` with `if (pnode)` (matching `:9847`).

- **Audit Unit / Packet:** `AU-1C-2-1` / `PKT-w71c2b-04` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **Status:** **PROMOTED -> [`G-189`](../G-189/README.md)** (confirmed `0xC0000005` null read AV in `vib_run_8`, Build `#1`, zero-mod Skeleton + Shield/Torch + `kill`, `rva+0x318076 [Actor.cpp:9828]`)
