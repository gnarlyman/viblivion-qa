**Harness issue (AI play).** Found through incident #667 (`vanilla_new_good_062`, The Lost Catacombs `010024BE`, quest "Priory of the Nine").

**Seen:** from step 86 on every walk towards the shrine ended `stuck` near (480, 1456, 292), at the foot of the broken wall that is the only way on (a jump of 105 units to (483, 1427, 369)).

**Cause 1, the wall:** Brienne was up twice (turns 4680-4684 and 4770-4773; the game itself said `support 2`, she stands, at height 363-368 of 369). `climb._land` went on for the very spot, and each step overshot it by about 20 units, to and fro, until she ran back over the edge. After four tries the spot is given up for the session, and the later walks only pushed against the wall.

**Cause 2, `heal`:** chosen 14 times at 542 of 566 health with -18 magicka. Astral Vapors keeps magicka from coming back, so each one failed as `low_magicka` and was offered again.

**Fix:** `climb._stands_up_there`: whoever has floor under the feet at that height is up. `care._still_dry`: after a heal that failed for want of magicka, none is offered until health falls, magicka rises or the disease is gone.

**Lab** from `vanilla_new_good_062_t04631`: up at the first try, at the door `010024BF` to the shrine after 685 frames, never stuck.
