# AI-273: `rejoin_path` walked off an Oblivion walkway

_Formerly H-469._

**Domain:** Harness / QA Runner & Scripts / AI play navigation
**Status:** Harness fix in place; live check pending.

## Finding

DeepSeek v15bd (`20261218_192133_9c65`, goal `find_heir`) had found Martin (`0001E725` stage 45)
and was in the Kvatch Oblivion Gate (cell `0x00021072`). After a Dremora Churl fight (3 casts,
3 swings, 148 to 126 HP) it was off the pathgrid on a high walkway.

- t224 `snap_pathgrid`: `no_effect`.
- t225 `rejoin_path`: the nearest node (`[1422.8, 15366.4, 4370.0]`) was 170 above the player.
  The walk went 351 units sideways, dropped 1088 and returned `wrong_floor`.
- t226-t229: still falling (`heal` returned `displaced`). z went 4275 to 2733, and the landing
  killed it.

## Fix

`navguide.rejoin_path` returns `node_on_other_floor` (with `dz` and a hint to go back or travel to
a mapped door or target) when the nearest node is more than `REJOIN_MAX_DZ` (100) above or below.

Test: `test_rejoin_path_refuses_a_nearest_node_on_another_level`. Live check: DeepSeek v15be
`20261218_194408_28a5`, from `20261218_192133_9c65_t02239` (same cell, before the fall).

## Live check v15be: `travel` walked off the same walkway

DeepSeek v15be (`20261218_194408_28a5`, from `20261218_192133_9c65_t02239`) died at t2. The survey
row for The Tower Portal to The Blood Feast said `approach_dz: -2071` and "no grid route
confirmed". `travel` walked straight at it (880 away) and returned `arrived` after falling from
z 4382 to 2333. It died on landing.

- `skills.travel` returns `no_safe_route` (with `dz` and a hint) when no grid route was planned,
  the goal is more than `BLIND_DROP_MAX` (300) below, and the drop is more than
  `BLIND_DROP_SLOPE` (0.5) per unit of ground distance.
- Test: `test_travel_refuses_a_blind_walk_toward_a_goal_far_below`. Restarted from the same node
  as DeepSeek v15bf `20261218_194805_a600`.
