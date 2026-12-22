# S-194: Character::EndDialogue dereferences null conversant/BaseProcess pointers and cross-corrupts restored ExtraPackage state via this->m_Extra

| Field | Value |
|---|---|
| **ID** | `S-194` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-012` (`RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
In `src/Oblivion/AI/Character.cpp:1606-1701`, `Character::EndDialogue()` checks `if (pconact)` and `if (ptaract)` at lines `1628-1632` (while still dereferencing `GetCurrentAIProcess()` unchecked at `:1629, 1631, 1634-1639`), then unconditionally dereferences `pconact`, `ptaract`, and `pconact->GetCurrentAIProcess()` across lines `1641-1688`. When either participant's `.esp` is absent on load, `DialoguePackage::InitLoadGame` (`DialoguePackage.cpp:244-249`) sets `pActor` or `pTargetActor` to `nullptr`, causing `EndDialogue()` to crash with `0xC0000005`. In addition, lines `1657, 1659-1661` and `1683, 1686-1687` call `this->AddChangeFlagsForPackage` and read `this->m_Extra` instead of `pconact->GetExtra()` / `ptaract->GetExtra()` (after `:1662` already deleted `this->m_Extra`'s `ExtraPackage` when `this == pconact`), cross-corrupting resumed package targets and flags on normal NPC-to-NPC conversations.

## Chronological Witness (`T0..T4`)
- **T0 (`src/Oblivion/AI/Character.cpp:931-938`):** `ModNPC` and `VanillaNPC` share a `DialoguePackage`; save is created mid-conversation.
- **T1 (`src/Oblivion/AI/DialoguePackage.cpp:244-249`):** Save is loaded without `ModNPC`'s `.esp`; `pdpack->pActor` resolves to `nullptr` while `VanillaNPC` retains `pdpack`.
- **T2 (`src/Oblivion/AI/ProcessLists.cpp:749`):** Dialogue interruption invokes `VanillaNPC->EndDialogue()`.
- **T3 (`src/Oblivion/AI/Character.cpp:1641`):** `pconact->GetAnimation()` dereferences `nullptr` (`0xC0000005`).
- **T4 (`src/Oblivion/AI/Character.cpp:1659-1687`):** When both actors are live, `this->m_Extra` overwrites `pconact`'s package target (when `this == ptaract`) or zeroes `ptaract`'s `ActionComplete`/`TargetActivated` flags after `:1662` removes `pconact`'s `ExtraPackage` (when `this == pconact`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Launch `Oblivion64.exe --guard-heap 1` with a 1-NPC `.esp`, start a conversation between `ModNPC` and `VanillaNPC`, and run `save enddiag_drop`.
2. Relaunch `Oblivion64.exe --guard-heap 1` without the `.esp`, load `enddiag_drop`, open console, and run `<VanillaNPCRefID>.StartCombat player`.
- **Confirming Oracle:** Immediate `0xC0000005` crash in `Character::EndDialogue` (`Character.cpp:1641-1656`).
- **Falsifying Oracle:** `EndDialogue` is unreachable with null participant/process across 5/5 runs.

## Proposed Fix & Ripple Surface
- Guard `pconact`, `ptaract`, and their `GetCurrentAIProcess()` pointers throughout `Character::EndDialogue`, and read/update package extra data and change flags exclusively on `pconact` (`pconact->GetExtra()`, `pconact->AddChangeFlagsForPackage`) and `ptaract` (`ptaract->GetExtra()`, `ptaract->AddChangeFlagsForPackage`) respectively.
- Pair with null-participant cleanup in `DialoguePackage::InitLoadGame` and `MiddleHighProcess::ProcessDialogue:1210`.

- **Audit Unit / Packet:** `AU-1C-6-1` / `PKT-w81c6a-05` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **Cross-Reference:** Companion to `[`S-197`](../S-197/README.md)` (`DialoguePackage` ctor/`InitLoadGame`/`Speak`/`pClosesConversation` null/dangling conversant pointers).
