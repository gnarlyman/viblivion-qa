# AI-128 · The Alchemy query lost known suppliers when planning a recipe

_Formerly H-322._

**Harness / QA Runner · fixed locally** in `belongings` and `progress`. Build 135, `field_training`.

`L5_terra_41` saw a listing for Lady's Mantle Leaves from Tertullian Verus for 10 gold at turn 603. The [trade screen](trade.png) shows the merchant. The price and name come from the menu data, option 14 below the visible portion of the list. The listing did not change the pack. Replaying turn 602 and then 603 reduces ingredients without an observed source from two to one in the matching recipe. Both are still missing.

The Alchemy query can show one compatible pair with known effects, separating ownership, loaded plants and historical quotes. Neither availability nor yield is guaranteed. Inventory category searches also accept ingredient, apparatus and potion terms. `tests/test_play_recipe_sources.py` rejects ambiguous names, incomplete packs, wrong-side offers and combinations with a known shared harmful effect.
