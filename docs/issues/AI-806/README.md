# AI-806: Walked off a ledge into lava, and stood in it at the door that leads out

**Type:** AI Play / Navigation. **Status:** fixed by [#75](https://github.com/gnarlyman/viblivion-qa/pull/75). The way out of the lava is shown in the game, the ledge by tests only. Found on 2026-12-27 in `batch1_good_035` and `_036` (Elara), where it was a death.

**Seen:** in The Bowels (cell `0x0003B59D`) she was told to go to door `00026C41`, 1,637 units away and 641 below her. At turns 7347 to 7354 she walked straight off a ledge and landed in the lake of lava at the bottom. The door was within reach from there. Each try to use it ended with "wrong floor", because the door is 153 units above the lava. She burned to death beside it.

**Causes:**
1. She stood at a place that the path grid does not cover, so there was no route. Without a route she walks in a straight line if the way is not too steep. The drop is spread over the whole distance: 0.39, and the limit is 0.5. The check for pits looks at path points, and there are none over the lava.
2. "Wrong floor" was answered before anyone asked whether the door can be reached from where she stands.
3. The model that picks the moves chose to attack while she was in the lava. That was not counted as a failed move, so it was offered again.

**Fix, for every character and driver:**
- Indoors, with no route and a goal more than 300 units below, she does not walk. The move ends with "no safe route", and another way is looked for.
- A door within reach of her eyes is used, whichever floor it belongs to.
- An attack that ends in lava counts as failed.

**Shown in the game,** from save `batch1_good_035_t08202`, standing in the lava:

| Session | Code | Result |
|---|---|---|
| `lavalake_old1` | before | "wrong floor", twice |
| `lavalake_new1` | after | At the door, through it, outside with 369 health |

**How often:** in 60 sessions of `batch1` this was the only walk indoors without a route and with such a drop.

**Code:** `skills.py` (`go_to`), `rt_play/pilot.py` (`_judge`). **Test:** `test_play_travel.py`.
