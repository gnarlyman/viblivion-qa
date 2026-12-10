# H-133: The Shim's Same-Frame `GetTickCount` Step Passes `UpdateLoadingSequence`'s 3 s Gate During the Save Load, So `PreLoadMenus` Runs Earlier Than on Retail

| Field | Value |
|---|---|
| **ID** | `H-133` |
| **Domain** | Harness / QA Shim |
| **Category / Title** | The Shim's Same-Frame `GetTickCount` Step Passes `UpdateLoadingSequence`'s 3 s Gate During the Save Load, So `PreLoadMenus` Runs Earlier Than on Retail |
| **Status** | **OPEN — prototype** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Within one frame, the shim advances `GetTickCount` 1 ms per call after 64 calls. During the one-frame save load this passes `TESSaveLoadGame::UpdateLoadingSequence`'s 3 s gate, so `PreLoadMenus` (StatsMenu, 72 `Tile::Value::DoAll` draws) runs from `LoadingMenu::SetPercentage` inside `LoadQueuedPriority`, before the player's 3D load. On Retail it runs from `EndLoadingSequence`, because the stand-in advances only 20 µs per read. The pre-world draw totals stay equal, but the order of which code gets which random value differs. Prototype `VIBQA_SAMEFRAME_TICK_DIV=50` (scratch DLL `g74\shimproto`) restores Retail's order but moves world entry 102 → 107. **2026-12-08 tick-divide test (`VIBQA_SAMEFRAME_TICK_DIV=50`, DLL `CBC075CA…`, build 69 + seed match, 10 movers, two passes):** took effect (world entry frame 102 → 107, seed handover at frame 96), but 9 of 10 headlines are identical to seed match alone to 0.01 pp (creature_brawl, exotic_creatures, npc_brawl, quest_stages match shot for shot). Restoring Retail's `PreLoadMenus` order changes nothing measurable in-world; low priority.
