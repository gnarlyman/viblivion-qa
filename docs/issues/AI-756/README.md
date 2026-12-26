# AI-756: Into a trap for a mushroom

**Type:** AI Play / Navigation. **Status:** fixed in code and tests, not yet seen in a run. Found on 2026-12-26 in `rt_life_51` and `rt_life_53`.

**Seen:** In a dead end of Hrota Cave grows one mushroom, and a rockfall waits for whoever goes there. Mazgra went for the mushroom in both sessions. The rocks took 125 of 327 health, and lay before the way out ([AI-752](../AI-752/README.md)).

**Cause:** The harness knew that the trap was there, and not where it goes off. Its routes had no price for such a trap, and the search for plants and things to loot did not ask what lies on the way.

**Fix, for every character:**

- All 225 boxes in the game that set off a trap are known in their real size.
- A way through one costs as much as a detour of 1,200 units, so a way round comes first. She still goes through when there is no other way.
- `gather`, `loot` and the small stops on the way leave out what she can get to only through a trap. Whatever a quest or a plan names is still fetched.

**Tests:** `tests/test_play_zones.py`. On the recorded steps of `rt_life_53`, the mushroom is left out from every spot before the trap, and is allowed once she is past it.
