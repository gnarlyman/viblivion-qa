## Classification
- **Domain:** Game Issue — AI/Combat/Physics (Vanilla raw-pointer lifetime UAF)
- **Rule / Axes:** `PB-001` (`RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`)
- **Severity:** `HIGH`

## Root Cause
When an out-of-combat actor is blocked by a locked door `D`, `PathLow.cpp:700` calls `Actor::InitiateMovementBlockedPackage(D, false)` (`src/Oblivion/AI/Actor.cpp:2077-2079`), storing a raw `TESObjectREFR*` in `Actor::pAddMovementBlocked` without calling `D->SetTargeted(true)`. If the actor enters combat (`InitiateMovementBlockedPackage(..., true)` returns early at `:2078` before `this->pAddMovementBlocked = 0` at `:2080`), dies, or is disabled before the next `:4869` package tick consumes `pAddMovementBlocked`, the raw pointer remains latched. Because `D` is neither marked `Targeted` nor scrubbed by `ProcessLists::ReferDestructorNullOut`, destroying dynamic door `D` leaves `pAddMovementBlocked` dangling, crashing `Actor::SaveGame` at `Actor.cpp:3501` (`pAddMovementBlocked->GetFormID()`) or post-combat package creation at `Actor.cpp:4869`.

## Standalone Reproduction (`Oblivion64.exe`)
1. Launch `Oblivion64.exe --guard-heap 1` from any save.
2. Place and lock a dynamic `0xFFxxxxxx` door `D` (`placeatme <DoorBaseID> 1`, `<D>.lock 100`) blocking non-combat NPC `A`'s path.
3. As `A`'s movement step hits `D` (before `A`'s next AI package tick clears `pAddMovementBlocked`), open console and run `<A>.startcombat player` (or `<A>.kill`) to latch `pAddMovementBlocked == D`.
4. Delete `D` (e.g. `eval DeleteReference <D>`) and run `save uaf_repro` -> `0xC0000005` UAF at `Actor.cpp:3501`.

## Proposed Fix
Call `pBlocker->SetTargeted(true)` whenever `Actor::pAddMovementBlocked` stores a non-null `pBlocker != this`, and scrub `pActor->pAddMovementBlocked` to `nullptr` inside `ProcessLists::ReferDestructorNullOut` when `apRef` is destroyed.

- **Audit Unit / Packet:** `AU-1C-2-2` / `PKT-w71c2b-06` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **PR Relation:** `NONE`
