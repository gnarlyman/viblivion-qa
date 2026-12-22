## Summary
Two reachable null-pointer dereferences exist in `PlayerCharacter` grab/mouse-spring handling:
1. **`CreateMouseSpring` (`PlayerCharacter.cpp:9239` vs `:9241`):** Calls `apObject->IsActor()` (active by default because `bAllowHavokGrabTheLiving` is `false`) two lines **before** `if (!apObject || !apObject->GetParentCell()) return;`. Reachable via `UpdateDropSpring:4101` when `InitLoadGame:2713` nulls an unresolved `pGrabbedObject` without resetting `eGrabType == GRAB_INVENTORY_DROP` (overlaps `PKT-w71c3a-01` secondary note).
2. **`UpdateMouseSpring` (`PlayerCharacter.cpp:10571` and `:10543-10545`):** Dereferences `ppickedRef->Get3D()->GetWorldBound()` without checking `ppickedRef` or `ppickedRef->Get3D()` (reachable with zero `.esp`s whenever a Telekinesis-held or Z-grabbed object is `disable`d or unloads 3D), and dereferences `pCell` / `pWorld->PickObject(pd)` unchecked.

*(Note: Sub-claim `DestroyMouseSpring:7155` `pWorld->MarkForWrite()` / `UnMarkForWrite()` was **refuted** as a Windows x64 crash — `bhkWorld.h:487,490` guards `if (this)` inside both inline non-virtual methods.)*

## Standalone Repro (`Oblivion64.exe`)
1. Launch `Oblivion64.exe`, load any save near a movable clutter object, and hold-grab it (Z key) or hold it with Telekinesis against a room floor/wall.
2. Open console, click the held reference, execute `disable`, and close console.
3. `UpdateMouseSpring` (`PlayerCharacter.cpp:10571`) dereferences `ppickedRef->Get3D()` (`nullptr`) -> `0xC0000005`.

## Fix Direction
- Hoist `if (!apObject || !apObject->GetParentCell()) return;` above `:9239` in `CreateMouseSpring`, and reset `eGrabType = GRAB_NONE` when `pGrabbedObject` nulls in `InitLoadGame` / `UpdateDropSpring`.
- In `UpdateMouseSpring`, guard `if (!pCell) return;`, `if (!pWorld) return;`, and if `!ppickedRef || !ppickedRef->Get3D()`, call `DestroyMouseSpring()` and return early.

- **Audit Unit / Packet:** `AU-1C-3-1` / `PKT-w71c3b-04` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **Cross-Reference:** Cross-slice companion: `CreateMouseSpring:9239` overlaps `[`S-135`](../S-135/README.md)` secondary note; `DestroyMouseSpring:7155` `MarkForWrite()`/`UnMarkForWrite()` **refuted** as a Windows x64 crash per `bhkWorld.h:487,490` `if (this)` (Playbook `v1.5` `FP-011`).
- **PR Relation:** `NONE`
