# The floor search gives up on a slope because she came down it before, and leads through gaps as narrow as she is

**Class:** AI play (harness), walking. 2027-01-01, 17:10 MST.

## Seen
`batch1_good_227` (Elara, Realm of Peryite) came down a slope between two rocks at (57220,55720) and later had to go up again. Five walks in a row ended "stuck" there, and the session ended as "stalled". 228 started at the same place and got past only by a lucky jump link.

## Why
1. **Tries were counted for good.** `footing.past` looks twice at one place and then never again. Both looks had been used on the way down, and both had been a success. On the way up the search was not asked at all. In five days of records 3,189 searches were a second one at the same place: 478 of them went to the other side, and in 2,188 the first one had got through.
2. **A gap one column wide (16 units) cost hardly more than open ground.** Of 4,000 recorded walks over the floor 367 led through such a gap, and 185 (50 %) were held up right there. Of the walks with no such gap 34 % were held up anywhere.

## Fix
1. A try counts only for the same side, and for 300 steps (`WITHIN`, which the spots that held her up had already).
2. To enter such a gap costs 300, as much as a spot that has just held her up (`_HELD_PRICE`). Of 357 recorded ways this changes 9: 8 that had ended in the gap, and 1 that had not.

## Tried
Lab `lab_per1` from the save in which 228 began: after the gap had held her up, the search took her over the rock to the west, and she walked on uphill.
