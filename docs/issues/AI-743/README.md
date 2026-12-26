# AI-743: She slept with Porphyric Hemophilia and became a vampire

**Type:** AI Play / Health. **Status:** fixed, and seen in `rt_shara_60`: her first action there was to drink the cure. Found on 2026-12-26 in `rt_shara_59`.

**Seen:** Shara fought vampires in the Gutted Mine and caught Porphyric Hemophilia. Five plans in a row said "drink the Cure Disease potion" and "do not sleep while infected". She carried three of these potions. She never drank one, prayed at an altar that had already blessed her that day, went to bed for her level, and woke up a vampire, 11 game hours after the infection.

**Causes:**

- No action could drink a potion by name. The planner wrote it into its strategy, and there was no step for it. In older runs it asked the same way for water breathing before a dive (`rt_shara_23`) and for a cure of Chills (`rt_life_29`, ten plans).
- "The level is earned: to bed" did not look at diseases.
- The warning said "after about three days". The game's `VampireScript` counts midnights with the disease and never resets the count, not even after a cure. Shara had been infected before, in `rt_shara_45`.

**Fix, for every character and both drivers:**

- New action `drink {"query"}`: one potion from the pack, by its name or by what it does ("Cure Disease", "water-breathing potion"). Potions that also do harm are never chosen. Healing potions stay with `heal`.
- With a disease and a cure in the pack, `rt-play` drinks it without a question once she is outdoors or in a town, or when midnight is near. In a cave she would catch it again at once.
- With this disease she drinks the cure before she lies down. Without a cure she does not go to bed by herself, and the first try to sleep is refused with the reason. A character who wants to be a vampire can choose it again.
- The warning tells the real rule. The goal and the card "Cure" name the potion when she carries one.

**Tests:** `tests/test_play_potions.py`, `tests/test_play_onward.py`.
