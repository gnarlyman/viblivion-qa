# S-197: DialoguePackage retains null/dangling conversant pointers across missing-plugin InitLoadGame and ReferDestructorNullOut, crashing in DialoguePackage ctor and Speak

| Field | Value |
|---|---|
| **ID** | `S-197` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-012` (`RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`DialoguePackage` stores three raw `Actor*` pointers (`pTalkingActor`, `pActor`, `pTargetActor`). In `DialoguePackage::InitLoadGame` (`src/Oblivion/AI/DialoguePackage.cpp:244-249`), missing-plugin FormIDs resolve to `nullptr`, yet the broken `DialoguePackage` stays alive on the surviving conversant and on `pPlayer->pClosesConversation` (`PlayerCharacter.cpp:2672-2674`). Any new NPC conversation within 800 units of the player calls `pPlayer->pClosesConversation->pTargetActor->GetDistanceFromReference(pPlayer, 0)` (`DialoguePackage.cpp:45`), immediately faulting at `TESObjectREFR.cpp:4278` (`this->pParentCell` on `nullptr`), while `DialoguePackage::Speak` (`:295-296, 307-308, 366, 395-396`) also dereferences `pActor`/`pTargetActor` unchecked. Furthermore, `ProcessLists::ReferDestructorNullOut` (`ProcessLists.cpp:3553-3574`) restricts `EndDialogue()` cleanup to `i < 2` actors whose `GetCurrentPackageTarget() == apActor`, leaving `DialoguePackage` raw actor fields and `pPlayer->pClosesConversation` unscrubbed when a `0xFFxxxxxx` conversant lost its process prior to destruction.

## Chronological Witness (`T0..T3`)
- **T0 (`src/Oblivion/AI/DialoguePackage.cpp:44-46`):** `VanillaNPC` starts a conversation targeting `ModNPC` within 800 units of `pPlayer`, setting `pPlayer->pClosesConversation = pdpack`; save is created.
- **T1 (`src/Oblivion/AI/DialoguePackage.cpp:248-249`, `PlayerCharacter.cpp:2672-2674`):** Save is loaded without `ModNPC`'s `.esp`; `pdpack->pTargetActor` becomes `nullptr` while `pPlayer->pClosesConversation` remains `pdpack`.
- **T2 (`src/Oblivion/AI/DialoguePackage.cpp:45`, `TESObjectREFR.cpp:4278`):** Starting any conversation within 800 units calls `GetDistanceFromReference(pPlayer, 0)` on null `pTargetActor`, faulting on `this->pParentCell` (`0xC0000005`).
- **T3 (`src/Oblivion/AI/ProcessLists.cpp:3553-3574`):** Runtime destruction of a processless `0xFFxxxxxx` conversant fails to scrub `DialoguePackage` holders in `i >= 2`/disabled states or `pPlayer->pClosesConversation`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Launch `Oblivion64.exe --guard-heap 1` with a 1-NPC `.esp`, run `VanillaNPC.StartConversation ModNPC` within 800 units of the player, and save (`save closesconv_drop`).
2. Relaunch `Oblivion64.exe --guard-heap 1` without the `.esp`, load `closesconv_drop`, and trigger any NPC conversation within 800 units (or let `VanillaNPC` tick `Speak()`).
- **Confirming Oracle:** Immediate `0xC0000005` crash at `TESObjectREFR::GetDistanceFromReference` (`TESObjectREFR.cpp:4278`) from `DialoguePackage::DialoguePackage` (`DialoguePackage.cpp:45`) or in `DialoguePackage::Speak`.
- **Falsifying Oracle:** `pPlayer->pClosesConversation` and the orphaned `DialoguePackage` are nulled/ended on load with zero null dereferences.

## Proposed Fix & Ripple Surface
- Null-check `pClosesConversation->pTargetActor` in `DialoguePackage::DialoguePackage` (`DialoguePackage.cpp:45`), clear `pClosesConversation` / abort `DialoguePackage` when `pActor` or `pTargetActor` resolves to `nullptr` in `InitLoadGame` / `FinishInitLoadGame`, null-guard `pActor`/`pTargetActor` in `Speak()`, and scrub `DialoguePackage` actor pointers + `pPlayer->pClosesConversation` across all process tiers in `ReferDestructorNullOut`.

- **Audit Unit / Packet:** `AU-1C-6-1` / `PKT-w81c6b-03` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **Cross-Reference:** Companion to `[`S-194`](../S-194/README.md)` (`Character::EndDialogue` null participant/process derefs and `this->m_Extra` cross-corruption).
