# H-146: `s_moveto_offset_placement_z` Is Bimodal: the Weather Re-Roll at Each `moveto` Decides the Horse's Drift

| Field | Value |
|---|---|
| **ID** | `H-146` |
| **Domain** | Harness / QA Runner & Scripts (scenario) |
| **Category / Title** | `s_moveto_offset_placement_z` Is Bimodal: the Weather Re-Roll at Each `moveto` Decides the Horse's Drift |
| **Status** | **OPEN** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Found in G-54 work: `ResetWeather` re-rolls at each moveto (H-124), and the roll decides where the pinned horse drifts, which decides where the player lands for `0 ±120 0`. Roll F0: every build bit-repeatable with gaps 0.65–4.19 u by build; other rolls (EC, F2, EF): 3.2–3.7 u on every build. One run per build can reverse a conclusion (the first g54c batch had the fix at 3.7 u). Retail `state.log` has no weather field, so Retail's roll can't be checked. Proposed: pin the horse's Z and re-pin its x/y right before each moveto, read the horse's position directly, and log the current weather in both state logs.
