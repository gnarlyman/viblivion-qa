# ~~H-161: `player.GetDisease` Prints "UNIMPLEMENTED…" on Retail, Nothing on viblivion~~

| Field | Value |
|---|---|
| **ID** | `H-161` |
| **Domain** | Non-Issue (game: in-tree OBSE) / QA Runner & Scripts |
| **Category / Title** | `player.GetDisease` Prints "UNIMPLEMENTED…" on Retail, Nothing on viblivion |
| **Status** | ~~**FIXED (QA)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`s_script_actor_queries` f12596: Retail prints `UNIMPLEMENTED: GetDisease >> 0.00`, viblivion nothing. `src/OBSE/CommandTable.cpp:2047-2051` replaces vanilla GetDisease with OBSE's `IsDiseased`; the vanilla handler that prints the line is `TESConditionFunctions.cpp:520-526`. The console scrollback is one line off (94.78 vs 96.88 for neighbours, both passes). Fix: drop the `player.GetDisease` line (script 11909/11953/11956). Upstream note: if vanilla console output matters, the remap could keep the vanilla print. **Fixed (2026-12-08):** the `player.GetDisease` text and Enter keys (11909/11953/11956) were removed. f12596 93.26 → 95.36; headline 97.13 → 97.17 / 97.17 (R#5779 vs V#5828, V#5837).
