**Class:** AI Play Issue (harness).

## Seen
`vanilla_new_evil_081` and `_082` (Veyrala, level 20, both started from the same save): dead at nearly the same place, cells `00007D59` and `00007D38`, about (-100900, 13000), beside "A Gate to Oblivion". Killers: a Storm Atronach, then a Daedroth.

Both were on a long walk across the land that led past the open gate. In 082 the goal was an Aloe Vera plant 72,000 units away, picked after nearer walks had ended with `companion_attacked`.

## Causes
1. A walk knows nothing of the places where this character died before. The career has them (`losses` in `career.jsonl`: cell, foes, level), and `rt_play/commitment.py:deaths_at` weighs them for a *goal*, not for the *way* to it.
2. The offers of `survey` do not say that an open Oblivion Gate lies on the way; its daedra come back every few days.
3. `companion_attacked` ends each short walk while Everscamps follow: every enemy attacks them, they cannot die for long, and Veyrala cannot send them away yet. So the planner goes for things farther and farther off.
4. Nothing weighs 72,000 units on foot against one plant.

## Direction
One question, one owner: "what does this way cost her?" The way to an offer passes places where she died at this level, or an open gate â†’ say so in the offer, and lead the path round when it is cheap. `companion_attacked` should not end a walk for a companion that she neither needs nor can protect.

## rt_play Side (In Soak)
- **PR #496** (`da6d93c499b170cfbaf923a3b6ce016fddf6f388`, unverified live):
  - `commitment.deaths_at` extended with `way_cells`, `origin_cell`, `origin_pos`, `dest_points`, and `way_reach` (`4096.0` u adjacent exterior cell + exterior segment-to-box corridor ignoring death cells behind the start); added `way_deaths` / `format_way_deaths`; wired `origin_cell` / `origin_pos` into `verify_leave` (`too_strong`).
  - `pilot._moves` annotates survey offers with `way_deaths`; `moves._danger` surfaces `danger`, `on_the_way` / `way_danger`, and `way_deaths`.
  - Survey row keys consumed automatically: `way_cells` / `path_cells` / `route_cells` and `on_the_way` / `way_danger`.
  - Kept open for `@claude-lead`'s `play/` path & survey offer side.
  - Verified: `ruff check src tests` (`All checks passed!`); 8 `tests/test_rt_play*.py` files (`501 passed, 1 warning in 9.50s`).

## 2027-01-01: the `play/` side (#498)
Everscamps (`0004F9CD`) bring themselves back ten seconds after their death by their own script. A follower that does so is no longer defended or waited for, and an enemy after it no longer ends a walk (`companions.py`, by `bestiary.rises`).

Not done: a warning for an open Oblivion Gate on the way before the first death there. The deaths themselves are weighed along the straight line to an offer since #496.

## `way_deaths` destination cell/site follow-up (#502)
- **PR #502** (`2110c90a894da2e16f562abdf4cd86f7e8076924`, unverified live):
  - `commitment.way_deaths` now includes `offer["cell"]` and `world.door_destination(offer["ref"])` (for `DOOR` offers) even when `way_cells` is absent, while skipping cells equal to `origin_cell` or inside `origin_space`'s `world.site` (matching `fell.py:42` without altering `deaths_at` for `verify_leave`).
  - Resolves `via_ref` / `getting_there["ref"]` via `world._by_ref` into `dest_points` for exterior corridor matching to indoor entrances, and supports string `by_map_from` stop names via `world._set_down(...)`.
  - Verified: `ruff check src tests` (`All checks passed!`); 8 `tests/test_rt_play*.py` files (`502 passed, 1 warning in 9.73s`).
