# AI-274: no healing potions before Kvatch; gathering stayed local

_Formerly H-470._

**Domain:** Harness / QA Runner & Scripts / AI play alchemy
**Status:** Harness fix in place; live check pending.

## Findings

- DeepSeek v15bf (`20261218_194805_a600`, `find_heir`) entered the Kvatch Oblivion Gate carrying
  19 kinds of ingredient and alchemy equipment, but no potion. A Dremora Churl killed it (AI-267).
- DeepSeek v15bg (`20261218_200035_3194`, `field_alchemy`) harvested ingredients and brewed, but
  only Restore Fatigue. It found no reachable Cairn Bolete, and the goal accepts any one brew.
- Haiku v17ai (`20261218_194805_f22e`) stayed in exterior cell `0x00007BA1` for 224 turns,
  repeatedly activating plants it had already picked bare.
- `consult alchemy` gave `out_of_reach` for Restore Health ("Don't make a long trip ... A known
  heal spell already covers healing"). That works against gathering trips before dangerous quests.

## Changes

- `World.plant_grounds(wanted, cell, pos)` ranks exterior 3x3-cell areas by how many unowned
  plants of the wanted kinds the master file places there. An area needs at least two
  ingredients, and the score is discounted by distance. Each row gives `near` (a map label),
  `plants`, `dist` and `pos`.
- When the recipe is missing ingredients, `consult alchemy` adds `gathering_grounds`. For Restore
  Health it replaces `out_of_reach` with a `gather_trip` hint.
- Real data, from Haiku's cell near Fort Nikel:
  - At Alchemy rank 25-49 (two visible effects), the thickest Restore Health grounds are on the
    Gold Coast: near Fort Wariel (18 Lady's Mantle, 5 Aloe Vera), near Varus Camp (14 Aloe Vera,
    4 Lady's Mantle) and near Gottshaw Inn.
  - At rank 0-24 only Lady's Mantle and Cairn Bolete qualify. The one area with both, near
    Barren Cave, has a single plant of each.
- New goal `kvatch_prep` (self-directed, uses the field-training text with target level 6): brew
  and carry at least five Restore Health potions, and reach saved level 6, before Kvatch.
- Test: `tests/test_play_plant_grounds.py`.

## Live check

DeepSeek v15bh `20261218_201509_ee1c` (`kvatch_prep`, from `20261218_200035_3194_t00623`), and
Haiku v17aj `20261218_201509_eceb` (`field_training`, from `20261218_194805_f22e_t01234`).

## Follow-up: what the next Alchemy rank unlocks

DeepSeek v15bh (`20261218_201509_ee1c`, Alchemy 16) harvested Aloe Vera and then called it "not a
healing ingredient". At ranks 0-24 only the first effect is visible, so Restore Health needs
Lady's Mantle plus the rare Cairn Bolete, and no area in range had both. So `gathering_grounds`
was correctly empty.

- `consult alchemy` now adds `next_rank_unlocks` when ingredients are missing. It gives the rank
  (`25 * slots`), the ingredients that start to count at that rank, where they grow, and a hint
  to brew carried pairs to train toward it.
- On DeepSeek's real t73 state, the result lists Aloe Vera Leaves and these grounds:
  - Near Dasek Moor, 4920 away: 8 Aloe Vera, 3 Lady's Mantle.
  - Near Gottshaw Inn: 10 Aloe Vera, 6 Lady's Mantle.
  - Near Fort Wariel: 18 Lady's Mantle, 5 Aloe Vera.
- Test: `test_gathering_grounds_follow_the_effects_visible_at_the_alchemy_rank`. Restarted as
  DeepSeek v15bi `20261218_202744_f860` and Haiku v17ak `20261218_202744_4ef3`.

## Follow-up: stock 10 of each ingredient before brewing (user rule)

The user's rule: stock at least 10 of each ingredient before crafting anything.

- `PlaySession._brew_unstocked` refuses an alchemy-menu `Create` while any ingredient in the
  mixture is under `BREW_STOCK` (10) carried. The refusal reports `carried` and points to
  `consult alchemy` for where the plants grow.
- The first allowed Create starts a batch (`_brew_batch`). Further Creates of the same mixture
  are allowed while the alchemy menu stays open, even below 10. The batch is cleared when the menu
  closes.
- The `next_rank_unlocks` hint no longer says to brew carried pairs right away. The `kvatch_prep`
  goal text and the field-training alchemy text now say to stock 10 of each and brew in batches.
  The earlier `kvatch_prep` bytes are archived under `goals/history/kvatch_prep/` (CRLF, matching
  the recorded `goal_sha256` `251ee39b...`).
- Test: `test_create_waits_for_ten_of_each_ingredient_then_brews_the_batch`. Restarted as DeepSeek
  v15bj `20261218_203916_060b` (near Dasek Moor) and Haiku v17al `20261218_203917_eba1`.

## Follow-up: `gather` action

DeepSeek v15bj (`20261218_203916_060b`) gained 6 ingredients in 84 turns, spending one turn to
walk to each plant and another to activate it.

- New action `gather` (optional `query`: a plant name), in `play/gather.py`. It walks to each
  loaded, unpicked plant within 2500, nearest first, and activates it. That is up to 12 plants per
  action.
- It skips plants that show a crime warning, and plants it already visited (`gathered_plants`).
  It stops on a nearby hostile, a menu, hazard or a 25% health drop.
- It reports `harvested`, `gained` per ingredient, and the last plants visited. Documented in
  `driver_clean.txt`.
- Test: `tests/test_play_gather.py`. Restarted as DeepSeek v15bk `20261218_205320_faeb`.

### Live check v15bk: gather works, low yield, repeated empty sweeps

DeepSeek v15bk (`20261218_205320_faeb`) used `gather` 20 times in 69 turns. The sweeps that found
plants gained about 24 ingredients, against 6 in 84 turns before. It now carries 4 Lady's Mantle
and 4 Aloe Vera.

- Many plants it reached gave 0. That is partly Oblivion's harvest chance. Some were probably
  picked bare in an earlier session: `gathered_plants` does not carry across sessions.
- After an empty sweep it called `gather` 12 more times in the same place. An empty result now
  adds `next_ground`: the nearest Restore Health ground more than 3000 away (including what the
  next Alchemy rank unlocks), with a hint to travel there.
- Restarted as DeepSeek v15bl `20261218_210413_5619` and Haiku v17an `20261218_210413_8e54`.

## Follow-up: gather walks to the next ground itself (DeepSeek v15bn)

DeepSeek v15bn (`20261218_213003_ee58`, t78-t93) was told by `next_ground` to "travel to Near
Gottshaw Inn (4813 away)" while standing at Gottshaw Inn's door. The place name pointed nowhere
new, so it called gather nine more times on swept ground. Many plants that it did reach yielded
nothing (`got: 0`), because Oblivion plants do not always give an ingredient.

- An empty `gather` (`no_plants`) now walks with `skills.travel` to the next ground's position.
  It keeps that ground in `session.gather_ground` until it is within 1500 units, then sweeps there,
  and adds the ground to `session.swept_grounds` so later picks look elsewhere. A walk that stops
  short returns `walking_to_ground` with the distance left.
- Test: `test_an_empty_gather_walks_to_the_next_ground_and_sweeps_there`. Restarted as DeepSeek
  v15bo `20261218_214615_4263`, from `20261218_213003_ee58_t02029`.
