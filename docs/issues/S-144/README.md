# S-Issue: Null `TESPackage*` Dereference in `PlayerCharacter::IsActorFollowingEscortingPlayer` (`bAll == true`)

- **Classification:** Game Issue - AI/Combat/Physics (Vanilla-inherited C++ null pointer dereference)
- **Severity:** HIGH | **Rule:** `PB-012` (`RAW_PTR_LIFETIME`) | **PR Relation:** `NONE`

## Root Cause
In `PlayerCharacter::IsActorFollowingEscortingPlayer` (`PlayerCharacter.cpp:1158-1164`), line `1158` checks `if (!pPack || pPack->GetLocationReference(apActor) != pPlayer)`, entering the block when `pPack == nullptr` under `bAll == true` (`ProcessLists::MoveActorsToJailMarker`, `ProcessLists.cpp:3363`). When `apActor->GetCurrentAIProcess()->GetTarget() == pPlayer`, line `1160` does not return `false`, and line `1162` unconditionally evaluates `pPack->GetPackType()` (`Package.h:279`, reading `PackData.cPackType`), causing `0xC0000005`.

## Standalone Repro (`Oblivion64.exe`)
1. From any save in `Oblivion64.exe` near a guard, put a loaded packageless actor into state `GetCurrentPackage() == nullptr` with `GetCurrentAIProcess()->GetTarget() == pPlayer`.
2. Run `player.setcrimegold 40` in console, yield/speak to a guard, and choose **Go to Jail** (`ProcessLists::MoveActorsToJailMarker`) -> `0xC0000005` at `PlayerCharacter.cpp:1162`.

## Proposed Fix
Guard line `1162` with `if (pPack && pPack->GetPackType() == 9) return false;`.

- **Audit Unit / Packet:** `AU-1C-3-1` / `PKT-w71c3a-10` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
