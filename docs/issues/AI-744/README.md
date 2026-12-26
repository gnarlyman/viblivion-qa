# AI-744: "Buy" in the plan opened no trade and never ended

**Type:** AI Play / Trade. **Status:** fixed, and seen in `rt_life_51`: she bought the fifth Ectoplasm in the first talk, and the quest moved on. Found on 2026-12-26 in `rt_life_50`.

**Seen:** Mazgra needed five Ectoplasm for "Drunk and Disorderly" and had four. The plan said "travel Claudette Perrick, buy Ectoplasm". She talked to the alchemist, never opened the trade, and went in and out of the shop. The same happened at Ogier Georick's, who had sold her his last one before. Together about four minutes and six plans.

**Causes:**

- `buy` worked only in an open trade menu, and nothing led there from the step. For `sell` and `repair` that existed.
- In a talk, a merchant's shelves are searched for what the errand names. The errand said "four Ectoplasm confirmed, one more from Claudette". The first number counted, so with four in the pack nothing was missing.
- After a merchant has told all they know, they are not offered for a talk again, also not for a trade.

**Fix, for every character:**

- What the plan says to buy is looked for in every talk with a merchant, for up to 90 percent of her gold.
- With `buy` as the next step and a merchant near, she talks to them for that, however often they were asked about other things.
- The step ends with the talk: bought, or failed with the reason ("not on their shelves", "they did not trade"). The planner hears it at once.
- A merchant who had none of it, or fewer than wanted, is not asked for it again until the shelves are filled, after three days.
- When the journal and the errand both name a number, the larger one counts. This part also works for `situation-v1`.

**Tests:** `tests/test_rt_play_life.py`, `tests/test_play_errands.py`.
