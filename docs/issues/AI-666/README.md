# AI-666: Always healed with the weakest spell

**AI Play / Magic** · fixed in code and tests · found on 2026-12-26 in `rt_life_28` and `rt_shara_43`

Both characters know Heal Major Wounds (25 health a cast) and healed with Heal Minor Wounds (8 a cast): 146 of 148 casts in eight sessions, with nearly full magicka. Outside a fight the harness always took the spell that costs least. Both casts take 1.8 seconds.

**Fix:** she takes the spell that brings her health back soonest. The strong one comes first, as often as her magicka allows, and the small one does the rest. How fast magicka returns is counted as the game does it (0.75 percent a second and 0.02 for each point of Willpower; checked against the recorded run). With time for a single cast she takes the strongest she can pay.

| Health missing | Magicka | Before | Now |
|---|---|---|---|
| 40 | full | 9.0 s | 3.6 s |
| 70 | full | 16.2 s | 5.4 s |
| 130 | full | 30.6 s | 19.0 s (Mazgra), 10.8 s (Shara) |
| 130 | 20 | 39.3 s | 39.3 s (Mazgra), 29.0 s (Shara) |

Practice still uses the small one, because each cast counts the same there.

In a fight the strong one was used only below half health. Now it is used whenever all of its 25 health is needed, with magicka for two casts.

**Open:** with Restoration above 50 there are stronger ones to buy. Nothing tells her so: the list of needs stops at Heal Major Wounds.

Tests: `tests/test_play_care.py` (`test_the_heal_that_brings_her_health_back_soonest` and the two after it), `tests/test_play_duel.py` (`test_the_strong_heal_comes_first_above_half_health_too`).
