# AI-428: "Countess Carvain" is not found, because she is called Countess Narina Carvain

**Status: FIXED on 2026-12-24, seen live.**

## Seen

`shara_after_046` and `shara_after_047` looked for "Countess Carvain", as the journal calls her, four times and found nobody. For "Countess
Valga" `onward_try_036` and `life_01_033` were sent to "Countess Valga's Bedchambers", a locked room, while Countess Arriana Valga held
court in the hall.

## Fix

If no person has the words in this order, `survey` looks for the one person who has all of them in their name with others between. With
more than one such person nothing changes. Checked with 27 queries on the real game data.

Live: `life_01_034`, decisions 13 to 18. "Countess Valga" led her to Countess Arriana Valga in the hall.

`world.World.whole_name`, `vision._survey`. Test: `tests/test_play_world.py`.
