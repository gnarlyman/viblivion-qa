# An expedition in a house or cave never ends when the character has left the place

**Domain:** Harness / AI play (`rt_play/pilot.py`, `_sync_expedition`; owner Team 1). Not a game issue.
**Found by:** soak incident #393, `vanilla_new_good_043` (Brienne).

## What happened
The expedition "Corruption and Conscience" (`city_interior`, root 00030213, Cheydinhal Bridge Inn) was still held while Brienne worked on "Where Spirits Have Lease" in Anvil, and even inside Benirus Manor. The plans of turns 98 and 103â€“125 were rejected or rewritten because of it: "you changed quests â€¦ not tried: Wooden Door to Cheydinhal Bridge Inn Basement". It ended by `surrender` at turn 125. The quest itself is dead (AI-1114), so its journal would never have moved.

## Cause
1. `_sync_expedition` closes only an `oblivion` expedition on leaving (`exited_gate`). `dungeon` and `city_interior` have no such rule.
2. `same_site` for those kinds is `P.is_interior(obs)`: **any** house or cave. So `note_cell` added The Count's Arms in Anvil and Borba's Goods to the region of an inn in Cheydinhal, and their doors became "not tried" ways.
3. A quest at a standstill (`quest_spots.silent`) does not end the expedition either.

## Proposed fix
- `same_site`: the cell's space is in `world.site(exp.root_cell)`
- close with `left_site` when the character stands in another site, or outdoors in another region, and the quest under way is another one
- close with `standstill` when `quest_spots.silent(session, exp.quest)` gives a reason
