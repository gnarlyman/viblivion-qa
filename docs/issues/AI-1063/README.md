# Other quests advancing wipe silent/broken quest_calls, and async planner engine_bug dedupe keys split by cell

**Class:** AI Play Issue (`viblivion-qa`)

## Root Causes

1. **Global `quest_updates.moves` / multi-cell reset in `src/vibqa/play/quest_spots.py` (`_call` & `silent`, PR `#340` / `dd3a194e`):**
   - `_call` wiped `times=0, broken=False` on every parked quest whenever the global `session.quest_updates.moves` counter increased (meaning obeying `"Leave it alone, do another quest"` immediately un-parked the broken quest) or when walking between cells of a multi-cell scene (`cur_cell != call.get("scene_cell")`).
   - `silent()` capped even `broken=True` quests at `LONGEST = 24.0` game hours instead of allowing exponential backoff up to `BROKEN_LONGEST = 720.0` (30 game days).
2. **Cell-scoped `dedupe_key` and umbrella-quest mismatch in `src/vibqa/rt_play/pilot.py` (`_record_planner_issue`) & `src/vibqa/ops/store.py`:**
   - `_record_planner_issue` blamed `self.focus.quest` even when `issue["ref"]` explicitly named another open quest (e.g., `Understanding Madness` instead of `The Lady of Paranoia` in `raw_incident #263`).
   - `dedupe_key` included `{cell}` even for quest-level `engine_bug`s, causing async planner completions from adjacent cells (`00012F53`, `00012F54`, `00012317`, `0004FE19`, `000158C4`) to bypass `OpsStore` deduplication for `G-214` (`#101..#274`).

## Planned Fix

- `src/vibqa/play/quest_spots.py`: Track each quest's own journal entry text (`quest_log.current(session).get(title)`) instead of global `moves` / `scene_cell`, require `title: str` in `reset_calls`, and add `BROKEN_LONGEST = 720.0` backoff for `broken=True` quests while keeping `LONGEST = 24.0` for unbroken silent spots.
- `src/vibqa/rt_play/pilot.py`: Match `issue["ref"]` case-insensitively against open quests before falling back to `self.focus.quest`, and emit cell-independent `planner:engine_bug:quest:{stage}:{quest}` dedupe keys.
- `src/vibqa/ops/store.py`: Deduplicate `planner:engine_bug:quest:...` against already-promoted legacy cell-scoped `planner:engine_bug:%:<quest>` rows.
