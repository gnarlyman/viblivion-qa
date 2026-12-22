## Classification
- **Domain:** Game Issue — AI/Combat/Physics (Vanilla null-pointer dereference / process-lifetime mismatch)
- **Rule / Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Severity:** `HIGH` | **Distinct from:** `S-108` (`ExtraFollower` UAF during `SaveGame`)

## Root Cause
In `Actor::MoveActorAndFollowers` (`src/Oblivion/AI/Actor.cpp:9254-9262`):
1. `pactor->pCurrentProcess->GetSitSleepState()` (`:9254`) assumes every `Actor*` in `ExtraFollower::pActorlist` has a live `BaseProcess*`, but `TESObjectREFR::Disable` (`TESObjectREFR.cpp:6072-6086`) deletes and nulls `pCurrentProcess` without removing the actor from its leader's `ExtraFollower` list.
2. `pactor->GetAnimation()->cSkipNextBlend = 1` (`:9258`) assumes any sitting/sleeping actor has a non-null `Animation*`, but `PROCESS_TYPE_MIDDLE_HIGH` actors in unloaded cells retain non-zero `cSitSleepState` (`MiddleHighProcess.cpp:583-586`) with no 3D/animation controller loaded (`GetAnimation() == nullptr`). Line `:9256` also dereferences `pProcess->GetCurrentFurniture()` without a null check.

## Standalone Reproduction (`Oblivion64.exe`)
- **Path A (`:9254`):** From any save with an active follower `<F>`, run `<F>.disable` in console, then fast-travel or activate any teleport load door -> `0xC0000005` at `Actor.cpp:9254`.
- **Path B (`:9258`):** With a sitting/sleeping follower `<F>` in an interior cell, run `coc AnvilExterior01` to unload `<F>`'s 3D into `MIDDLE_HIGH` while `cSitSleepState != 0`, then fast-travel or use a teleport load door -> `0xC0000005` at `Actor.cpp:9258`.

## Proposed Fix
Guard `pactor->pCurrentProcess` (and skip disabled followers if appropriate) before `:9254`, null-check `pProcess->GetCurrentFurniture()` at `:9256`, and null-check `Animation* pAnim = pactor->GetAnimation()` before setting `pAnim->cSkipNextBlend = 1` at `:9258`.

- **Audit Unit / Packet:** `AU-1C-2-1` / `PKT-w71c2b-05` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **PR Relation:** `NONE`
