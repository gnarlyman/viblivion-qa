# S-25: EventManager::Tick() .end() erase crash, infinite loop on pre-removed callbacks, and stuck kFlag_InUse

| Field | Value |
| --- | --- |
| **ID** | `S-25` |
| **Domain** | Game Issue (`viblivion`) / OBSE Runtime / Event Dispatch |
| **Rule / Severity** | `PB-009` / **`HIGH`** |
| **Audit Unit / Packet** | `AU-1D-1` / `PKT-runtime_eval-04` (`origin/main` @ `81c0ecd`) |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed (`NONE`); queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof

- **Locations:** `src/OBSE/EventManager.cpp:454-462, 760-801; src/OBSE/obse.cpp:49-70`
- g_mainThreadID is 0 until first OnFrame(), so early/off-thread events queue into s_deferredCallbacks with SetInUse(true). In Tick(): (1) if (!iter->iterator->IsRemoved()) lacks an else branch -> infinite loop holding s_criticalSection; (2) line 796 calls callbacks->erase(iter->iterator) with iter == s_deferredCallbacks.end() -> deterministic crash; (3) SetInUse(true) is never cleared.

## Chronological Witness (`T0..Tk`)

- T0 (obse.cpp:49-70): Event fires while g_mainThreadID == 0 or off-thread -> HandleEventForCallingObject queues DeferredCallback with SetInUse(true).
- T1 (EventManager.cpp:766): Pre-removed callback hits missing else -> infinite loop holding s_criticalSection.
- T2 (EventManager.cpp:796): Self-removing callback pushes to s_removedCallbacks; loop ends with iter == .end() and line 796 erases iter->iterator -> 0xC0000005 / heap corruption.

## Stage-4 Runtime Proof Plan (Zero Game Code Edits)

Minimal x64 OBSE plugin or startup event firing while g_mainThreadID == 0 (or off-thread) where callback removes itself or is pre-removed -> hang at :766 or crash at :796.

## Proposed Fix Direction & Ripple Surface

- **Fix:** Add else branch in Tick(), deduplicate CallbackList::iterator before SetInUse(false) and erasing stored iterator instead of iter, and initialize g_mainThreadID during OBSE init.
- `HORIZONTAL_SIBLING` `src/OBSE/EventManager.cpp:454-462` — Off-thread deferral loop puts ++iter inside if (!iter->IsRemoved()).
- `SINK_CALLSITE_SIBLING` `src/OBSE/obse.cpp:49-70` — Lazy g_mainThreadID initialization on first OnFrame().
