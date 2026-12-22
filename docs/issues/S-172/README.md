# S-172: MiddleHighProcess::ProcessBuyObject passes freed ObjectstoAquire::pExtra to Script::SetActionFlag

| Field | Value |
|---|---|
| **ID** | `S-172` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-001` (`RAW_PTR_LIFETIME`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`LowProcess::EvaluateReferenceforAquire` (`src/Oblivion/AI/LowProcess.cpp:2084, 2142`) caches raw un-refcounted `ExtraDataList*` pointers in `ObjectstoAquire::pExtra`. Although `HighProcess::ProcessBuyObject` (`src/Oblivion/AI/HighProcess.cpp:3331-3350, 3402, 3412`) was patched under `#ifdef VIBLIVION` with `Tes4LiveBuyExtra` *before* `Activate` / `RemoveItem` because freed `ExtraDataList` stacks crashed `Script::SetActionFlag`, `MiddleHighProcess::ProcessBuyObject` (`src/Oblivion/AI/MiddleHighProcess.cpp:4074-4095`) was left unpatched—and calls `pRef->Activate` (`:4080`) / `pact->RemoveItem` (`:4085`) *before* `Script::SetActionFlag(pact, pAquireObject->pExtra, 0x4000)` (`:4094`), creating both cross-frame and same-tick `ExtraDataList` UAF crashes.

## Chronological Witness (`T0..Tk`)
- **T0 (`src/Oblivion/AI/LowProcess.cpp:2084, 2142`):** `EvaluateReferenceforAquire` stores raw `ExtraDataList*` in `pAquireObject->pExtra`.
- **T1 (`src/Oblivion/AI/MiddleHighProcess.cpp:4085` / cross-frame):** Either the seller's stack is consumed/sold/merged while the buyer walks over, or `pact->RemoveItem` (`:4085`) synchronously frees the 1-count seller stack's `ExtraDataList*`.
- **T2 (`src/Oblivion/AI/MiddleHighProcess.cpp:4094`):** `Script::SetActionFlag(pact, ((ObjectstoAquire*)pAquireObject)->pExtra, 0x4000)` dereferences the freed `ExtraDataList*` -> deterministic `0xC0000005` UAF under `--guard-heap 1`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Flags / Fixture:** `--guard-heap 1` + minimal `.esp` with a seller NPC holding a 1-count owned extra-data item and a buyer NPC running an Acquire/Eat package in an interior cell.
- **Repro:** Let the buyer acquire `pAquireObject` and complete `MiddleHighProcess::ProcessBuyObject` off-screen (adjacent cell / `Wait` 1h or after `SellerRef.RemoveItem`).
- **Pass/Fail Oracle:** Confirm `0xC0000005` UAF inside `Script::SetActionFlag` from `MiddleHighProcess.cpp:4094`; falsified if 10/10 runs complete cleanly under `--guard-heap 1`.

## Proposed Fix & Ripple Surface
- Share `Tes4LiveBuyExtra` between `HighProcess` and `MiddleHighProcess`, and invoke `Script::SetActionFlag(pact, Tes4LiveBuyExtra((ObjectstoAquire*)pAquireObject), 0x4000)` *before* `Activate` / `RemoveItem` in `MiddleHighProcess::ProcessBuyObject` (`MiddleHighProcess.cpp:4074-4095`).
- Check `MiddleHighProcess.cpp:4091` (`PayGoldToActor` target argument) and `HighProcess::CreateWeaponAquireList` (`HighProcess.cpp:1484-1488`).

- **Audit Unit / Packet:** `AU-1C-5-2` / `PKT-w81c5bl-07` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
