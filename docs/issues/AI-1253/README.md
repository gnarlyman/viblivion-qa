# She does not strike at the creatures of the Shivering Isles from where her blow already reaches them

**AI Play Issue.** Found by comparing fights by kind of enemy.

## What happens
`batch1_neutral_189`, step 716: Veyra stands 155 units from an Elytra Noble, both bodies touching, and runs on at it
for seconds without a blow (`step_in`). The fight code held the reach of Goldbrand to end at 112 units there.

The game measures between the bodies: the distance less half the length of both (`GetDistanceBetweenFacingActors`).
`bodies.py` took those lengths from `Oblivion - Meshes.bsa` only. The skeletons of the Isles are in
`DLCShiveringIsles - Meshes.bsa`, so 304 creatures passed for as short as a person (17.6). Real: Elytra 73, Grummite 65,
Baliwog 64, Gnarl 75, Hunger 80, Shambles 48, Flesh Atronach 40, Scalon 84, Gatekeeper 61.

## How much it costs
- Last 96 hours, fights with one enemy: 192 with Elytras spend 17.8 % of their steps in `step_in` (4,240 fights with
  others: 1.9 %) and 17.3 % in a blow (others: 39.4 %).
- Elytra Matron: 1.06 blows in 10 s, the middle of 132 kinds is 2.74.
- Last five days, weapons held to reach 112: from between the old and the right reach 796 blows hit and 37 missed
  (96 %). Within the old reach: 2,003 and 71 (97 %). For those held to reach 138: 295 and 5.

It concerns every weapon with a reach other than 1.0. With a longsword a hit can teach a longer reach.

## Fix
`bodies.boxes` reads the skeletons from every mesh archive, with the reader that `nif.py` has already. The second
archive reader in `bodies.py` is gone. Sizes of the 663 creatures known before: unchanged.

## State, and a correction
Merged as [#563](https://github.com/gnarlyman/viblivion-qa/pull/563), not yet seen in a live career.

The commit message says that blows were held to end "up to 70 units too early". That was not counted and is wrong.
Counted over the 304 creatures: least 15.5, middle 57.8, 74 of them more than 70, most 129.2, and one of 316.9
(`0005290D`).

Lab `lab_ely1` (from `batch1_knight_233_t20561`), two Elytra Matrons: 6 and 7 blows, none missed, 5 and 4 taken, no heal
and one, no `step_in`. The weapon was longer than in the slow fights above, so the times do not compare directly.

## Open
In `batch1_knight_233`, steps 778 and 781, Urzara healed 8 and 14 times in a row 230 to 280 units from a Matron that
strikes from there, and struck 0 times and once. Whether the right reach ends that too has to be seen.

## Seen live (2027-01-01, evening)
Five kills or broken-off fights of `batch1_good_231` (steps 167, 191 to 194: Grummite Deathdealer, Hulking Scalon, Mended
Flesh Atronach) and one of `batch1_knight_235` (step 148: Elder Gnarl).
- 26 blows in six attacks, two of which ended `unreachable`. Everything they attacked died.
- The reach is now 177 for the Grummite, 188 for the Atronach and 195 for the Gnarl. Blows from 175, 181 and 188 hit the
  Atronach. The one recorded miss came from 240.
- No `step_in` among the most frequent kinds of steps; 40 to 69 % of the steps belong to a blow.

An Elytra has not been fought live with it yet.
