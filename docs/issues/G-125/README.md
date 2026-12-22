# G-125: Crash on Quit From a Loaded World — Persistent-Cell Reference Deleted Twice at Teardown (macOS)

| Field | Value |
|---|---|
| **ID** | `G-125` |
| **Domain** | Game Issue / Stability (teardown use-after-free; same class as [`G-53`](../G-53/README.md)) |
| **Status** | **Open** [fork #15](https://github.com/gnarlyman/viblivion/pull/15) (`b5dc6f4`). macOS crash on quit from a loaded world. #127 and #129 fix specific duplicate references. The general teardown fix remains unverified on macOS. |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary

Logged 2026-12-15 during the tracker refresh, from the fork PR description. Not reproduced here.

- The macOS build crashes (`EXC_BAD_ACCESS`) when the game quits from a loaded world.
- Three crash reports show the same stack: `TESObjectCELL::ClearRefList` <- `~TESObjectCELL` <- `~TESWorldSpace` (`delete pPersistentCell`) <- `TESDataHandler::ClearData` <- `TES::~TES`. The virtual call goes through a freed reference's vtable.
- One report comes from a build that already contains [new-coke/viblivion#112](https://github.com/new-coke/viblivion/pull/112) (`30628bd`, the `G-53` fix). So `#112` fixed one deleter, the fading summon, but not the whole class.
- Proposed cause, from the PR: during data clearing, `~TESObjectREFR` skips unlinking from its persistent cell, so any other deleter that runs during clearing leaves a dangling pointer in that cell's list.

## Next steps

- Compare the original macOS reports with a fresh quit from a loaded world after [#127](https://github.com/new-coke/viblivion/pull/127) and [#129](https://github.com/new-coke/viblivion/pull/129). The Windows reproduction in [G-146](../G-146/README.md) shares a stack but does not establish the macOS cause.
