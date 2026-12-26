# AI-742: A new plan sent her out of the shop she had just entered

**Type:** AI Play / Planning. **Status:** fixed in code and tests, not yet seen in a run. Found on 2026-12-26 in `rt_life_50`.

**Seen:** Mazgra entered "Fire and Steel" in Chorrol for a repair. At that moment a new plan took over. It had the repair too, but began with a porter in the street. She went out, spoke to the porter, and came back a minute later.

**Cause:** The planner writes for 10 to 16 seconds while the game goes on. It wrote the order of the steps when she was still outside.

**Fix, for every character:** When a new plan takes over and she stands in a shop that the plan visits later, the business there comes first: the talk with the merchant, repair, sell, buy. The rest of the plan keeps its order. It stays the planner's order when

- she would only talk there,
- a step there needs something she must fetch first, or
- nothing before it leads out of the shop.

`situation-v1` decides each move where she stands, so it does not have this fault.

**Tests:** `tests/test_rt_play_life.py`.
