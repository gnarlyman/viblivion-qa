# AI-727: Back to the same innkeeper, whose food she had just bought

**Type:** AI Play / Goals. **Status:** fixed in code and tests, not yet seen in a run. Found on 2026-12-26 in `rt_life_48`.

**Seen:** Mazgra needed cheap food to brew, for the last point of Intelligence. She went to Emfrid in Chorrol four times. She bought 15 pieces of food once. The visits after that brought none, because she had bought it all herself.

**Cause:** the text of the goal always named Emfrid, for every character and wherever she was. The harness also allowed another look at the same shelf after one day, but a shelf is filled again after three.

**Fix, for every character:** the goal names the nearest innkeeper who is at work, sells at least five kinds of this food (from the game's data, 21 people do) and whose shelf she has not bought from in the last three days (`market.food_shop_text`). With none left, it says nothing about innkeepers. The goal for healing potions uses the same rule. The search for repair hammers (AI-605) shares the code.

**Tests:** `tests/test_play_shop.py::test_food_is_bought_where_she_has_not_just_emptied_the_shelf`.
