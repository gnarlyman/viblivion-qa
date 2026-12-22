# S-109: TES::RunScripts detached pRunScriptOnceRefList defeats ~TESObjectREFR unregistration, causing UAF on sibling ref deletion

| Field | Value |
| :--- | :--- |
| **Status** | OPEN (Static Audit Candidate — awaiting runtime proof) |
| **Rule / Severity** | `PB-002` / `CRITICAL` |
| **PR Relation** | `NONE` |
| **Primary Location** | `src/TESShared/TES.cpp:3603-3615` (`TES::RunScripts`), `src/TESShared/TES.cpp:613-616` (`TES::RemoveRunScriptOnceRef`) |

## Summary
`TES::RunScripts()` detaches `pRunScriptOnceRefList` into a stack-local `plist` and zeroes `pRunScriptOnceRefList = 0` before iterating `plist` and invoking `pref->RunScript()`. If an earlier script in `plist` destroys a later sibling ref via `DeleteFullActorCopy` or `PurgeCellBuffers`, `~TESObjectREFR()` calls `tes->RemoveRunScriptOnceRef(this)`, which checks `pRunScriptOnceRefList` (now `0` or pointing to a fresh next-frame list) and fails to scrub `plist`. The loop then calls `pref->RunScript()` on the freed `TESObjectREFR`.

## Witness
1. **T0:** `refB` and `refA` (non-temporary refs in an unattached cell) are queued via `tes->AddRunScriptOnceRef()`, ordering `pRunScriptOnceRefList` as `[refA, refB]`.
2. **T1:** `TES::RunScripts()` moves `pRunScriptOnceRefList` to local `plist` and sets `pRunScriptOnceRefList = 0` (`TES.cpp:3603-3606`).
3. **T2:** `refA->RunScript()` runs `refB.DeleteFullActorCopy` (`TESScriptFunctions.cpp:3896`) or `PurgeCellBuffers` (`TESScriptFunctions.cpp:1022`), synchronously deleting `refB`.
4. **T3:** `refB::~TESObjectREFR()` calls `tes->RemoveRunScriptOnceRef(this)`, which no-ops because `pRunScriptOnceRefList` is null.
5. **T4:** Next iteration of `plist` invokes `pref->RunScript()` on freed `refB` (`TES.cpp:3611`).

## Runtime Proof Plan
Run `Oblivion64.exe` with page-heap / `--guard-heap 1` and a minimal `.esp` where a quest script queues two unattached-cell refs `[refA, refB]` into `pRunScriptOnceRefList` and `refA` executes `refB.DeleteFullActorCopy` (or `PurgeCellBuffers`); confirm access violation at `TES.cpp:3611`.

- **Audit Unit / Packet:** `AU-1B-4-1` / `PKT-w71b41-01` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
