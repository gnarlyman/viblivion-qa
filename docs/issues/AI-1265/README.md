# She runs hundreds of metres to a Nirnroot and turns round above it

**Classification:** AI Play Issue (the end of a walk to a mapped thing, `skills.travel_to` / `approach`).

## Seen
In two hours 11 walks to a Nirnroot Plant ended `wrong_floor` (1,150 to 7,600 frames each): she stands 60 to 110 units beside it, and it grows 80 to 240 units lower, on the bank below. Most often she then left without it. The spot at the bridge west of Bravil (`0006F103`) was visited four times in three sessions (`batch1_neutral_230` step 389, `batch1_neutral_231` step 167, `batch1_good_231` steps 61 and 85), the rock on the shore (`0006F0BC`) twice.

## Cause
The paths of the game do not come down to these plants. The walk ends where they end and calls that the wrong floor, although the ground itself leads down.

## Checked offline with the recorded places
For 7 of 9 the surfaces around her (`solid`) have a way down, 160 to 825 units long, with one harmless drop at most. Found in 0.1 to 0.3 s.
