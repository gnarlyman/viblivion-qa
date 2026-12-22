# S-196: DialoguePackage::Speak suffers synchronous self-deletion UAF when pCurrentItem->RunResult() triggers Character::EndDialogue()

| Field | Value |
|---|---|
| **ID** | `S-196` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-009` (`RAW_PTR_LIFETIME`, `ITERATOR_INVALIDATION`, `TEARDOWN_ORDER`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
In `src/Oblivion/AI/DialoguePackage.cpp:317-325`, when a spoken conversation item finishes its last response, `DialoguePackage::Speak()` calls `pCurrentItem->RunResult()` (`:320`) and then unconditionally executes `pConversation->NextItem(); pCurrentItem = ...` (`:321-322`). For any `TESTopicInfo` without the `Run Immediately` flag, `DialogueItem::RunResult` (`DialogueItem.cpp:286-289`) synchronously runs the topic result script (`TESTopicInfo.cpp:1091`). When that result script ends or interrupts the conversation (`StartCombat`, `Disable`, `Kill`, `evp`), `Character::EndDialogue` (`Character.cpp:1703`) immediately executes `delete pdpack;` -> `~DialoguePackage()` (`DialoguePackage.cpp:103`) -> `delete pConversation;`, causing `Speak()` to dereference and write into freed `this` and freed `pConversation` upon return.

## Chronological Witness (`T0..T4`)
- **T0 (`src/Oblivion/AI/HighProcess.cpp:2873`):** `pdpack->Speak(1)` runs on the tick after a conversation response finishes.
- **T1 (`src/Oblivion/AI/DialoguePackage.cpp:320`):** `pCurrentResponse` becomes null and `pCurrentItem->RunResult()` is called.
- **T2 (`src/TESShared/TESTopicInfo.cpp:1091`):** Result script executes synchronously inline.
- **T3 (`src/Oblivion/AI/Character.cpp:1703`):** Result script triggers `Character::EndDialogue()`, running `delete pdpack;` and `delete pConversation;`.
- **T4 (`src/Oblivion/AI/DialoguePackage.cpp:321-322`):** `pConversation->NextItem()` reads freed `this->pConversation` and dereferences freed `pConversation` (`0xC0000005` under `--guard-heap 1`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Launch `Oblivion64.exe --guard-heap 1` with a minimal `.esp` containing two NPCs and a non-`RunImmediately` conversation topic whose result script calls `StartCombat player`.
2. Start the conversation between the two NPCs and wait for the spoken response to complete.
- **Confirming Oracle:** Immediate `0xC0000005` crash at `DialoguePackage::Speak` (`DialoguePackage.cpp:321-322`).
- **Falsifying Oracle:** No freed-memory access occurs after `RunResult()` ends the conversation under `--guard-heap 1`.

## Proposed Fix & Ripple Surface
- Guard `DialoguePackage` lifetime across `DialoguePackage::Speak()` (e.g., deferred deletion flag / alive check on speaker's active `pCurrentPackage == this` before touching `this` or `pConversation` after `RunResult()`, plus null-guarding `pConversation`).
- Audit `HighProcess.cpp:2248,4398,10025` (`pgreettopic->RunResult`) for analogous re-entrant teardown.

- **Audit Unit / Packet:** `AU-1C-6-1` / `PKT-w81c6b-02` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
