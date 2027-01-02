**Question:** how does one get on from ground too steep to stand on? **Owner:** `play/solid.py` (`way`, `beside`), asked by `play/footing.py` (`past`).

Brienne `vanilla_new_good_076` steps 167-192 (2027-01-02): ten walks toward Boethia's Shrine ended "stuck" or "timeout" in ten minutes, the first at (146830, 37036, 9510). The way on was 200 units away.

- The floor map knows only floors up to 47 degrees. From a slope steeper than that, with no floor within 96 units, `way` looked for nothing and said "no way".
- Newest 140 sessions: of 6,297 looks made on a floor 6 % showed no way, of 381 made off a floor 37 %.

Fix: steep ground bears her level and down, never up. `beside` finds the floors she gets to like that (up to 400 units to each side), and the way starts there. Only while she walks; the stored tables are as before.

## Checked
- The 141 failed looks again (91 different ones): 37 now show a way, 28 have a floor beside them but no way on, 26 have no floor.
- Lab `lab_steep1` (build 424) from Brienne's save at the spot: one walk, 632 steps, 8,755 frames, arrived at the shrine.

## Open
- The game's path link from (146767, 37523) to (146964, 37202) goes up that slope, so she slides off it again until it is given up. 356 outdoor links have no way on the floor map (AI-1186). Idea: where the floor map knows a way round such a link, put it into the paths beforehand.

## Merged as #612
With slopes of more than 63 degrees taken as cliffs, and a slip at floors of height 0 mended, 40 of the 91 looks show a way, 31 have a floor beside them but no way on, 20 have none. The lab ran before these two changes.

Brienne got to the shrine in the end without this, on the way by the south (step 198).
