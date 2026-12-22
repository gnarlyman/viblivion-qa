# S-199: ProcessLists::NullOutSpectatorPackage Misses ExtraPackage-Shelved and RunOnce-Shadowed Holders Before SpectatorEvent Deletes Shared pSpecPackage

| Field | Value |
|---|---|
| **ID** | `S-199` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-002` (`TEARDOWN_ORDER`, `RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`SpectatorEvent` allocates a shared `SpectatorPackage* pSpecPackage` (`src/Oblivion/AI/SpectatorPackage.cpp:162`) assigned to spectating NPCs and destroys it in `SpectatorEvent::~SpectatorEvent()` (`:621`) right after calling `ProcessLists::NullOutSpectatorPackage(this)` (`src/Oblivion/AI/ProcessLists.cpp:1473-1505`). However, `NullOutSpectatorPackage` scans only `PROCESS_TYPE_HIGH` and `PROCESS_TYPE_MIDDLE_HIGH` (`i < 2`) and compares only `GetPackageThatIsRunning()`. Whenever a bystander's `pSpecPackage` is shelved into `ExtraPackage` (`Character::StartConversation`, `Character.cpp:931-933`), shadowed by `pRunOncePackage` (`AddScriptPackage`), or present in `i >= 2`, `NullOutSpectatorPackage` skips it and `delete this->pSpecPackage` leaves a dangling pointer.

## Chronological Witness (`T0..T3`)
- **T0 (`SpectatorPackage.cpp:162`):** Bystander `B` starts `E->pSpecPackage` during nearby combat.
- **T1 (`Character.cpp:931-933`):** `B` enters `StartConversation`, saving `E->pSpecPackage` in `ExtraPackage`.
- **T2 (`ProcessLists.cpp:1495` & `SpectatorPackage.cpp:621`):** Combat ends; `NullOutSpectatorPackage` misses `B`'s `ExtraPackage` and `~SpectatorEvent` deletes `E->pSpecPackage`.
- **T3 (`Character.cpp:1656-1664`):** `EndDialogue` (or `save`) dereferences freed `E->pSpecPackage` -> `0xC0000005` under `--guard-heap 1`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- In `Oblivion64.exe --guard-heap 1`, `coc ICMarketDistrict01`, start combat near bystander `B`, run `<B>.StartConversation player`, kill a combatant to end the `SpectatorEvent`, then run `save test_spec_uaf` and end dialogue.
- **Confirming Oracle:** `0xC0000005` AV reading freed `SpectatorPackage*` on save or `EndDialogue`.
- **Falsifying Oracle:** Clean completion of `save` and `EndDialogue` across 10/10 `--guard-heap 1` runs.

## Proposed Fix & Ripple Surface
- Walk all process lists `0..3` in `NullOutSpectatorPackage`, clear both `pCurrentPackage` (even when `pRunOncePackage` is active) and `ExtraPackage` (`GetPackageExtra() == pspecpackage`), and do not shelf `PTYPE_SPECTATOR` into `ExtraPackage` in `Character::StartConversation`.

- **Audit Unit / Packet:** `AU-1C-6-2` / `PKT-w81c6b-05` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
