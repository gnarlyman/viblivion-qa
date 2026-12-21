# AI-313: "path to Anvil" returned books titled "Guide to Anvil" instead of the city

- **Domain:** AI Play Issue (`AI-*`), survey (`src/vibqa/play/vision.py`, `world.py`).
- **Session:** Haiku v17cr, `20261219_142850_c2a1`, build 323, goal `kvatch_gear`.

## What happened

- In Chorrol, Haiku surveyed `path to Anvil` (t210, t214). `World.search` ranks every record whose name contains "anvil" by walking distance, so the six results were "Guide to Anvil" books in the Fighters Guild and nearby houses; behind them came blacksmiths' "Anvil" activators. Anvil's own doors, about 185,000 units away, never made the page.
- Haiku followed the "route" back into the Fighters Guild (t218-t220) and read the book twice (t221, t223), then gave up on Anvil.

## Fix (harness)

- `vision._named_item`: in a `path to` survey, carried item types (books, potions, weapons, armor, misc and so on) match only by their exact name.
- `World.known_town`: a place the map knows by its parts ("Anvil Main Gate", "Castle Anvil"). A `path to <town>` survey looks through a wider result set and keeps only doors and cells, so the town's doors fill the page. Replayed on the t214 observation: eight Anvil doors and cells, each routed out through the Wooden Door to Chorrol.

## Verification

- `tests/test_play_world.py::test_a_path_query_skips_items_named_after_the_place`; offline replay of t214 above. Live check pending.
