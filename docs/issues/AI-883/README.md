# {ID}: Repairs stop at the first strike above 100 %, although Armorer 75 allows 125 %

**Domain:** AI play (harness), not a game bug. Work order #10.

## What the game allows
`RepairMenu.cpp`: from Armorer 75 (Expert) the player's own Repair list holds every weapon and armor below 125 %, and
each strike may raise a piece up to `max health * 1.25`. A smith stops at 100 %. Weapon damage scales with
`0.5 + 0.5 * condition` (125 % = +12.5 %), armor rating with the condition itself (+25 %, total capped at 85),
and the extra health is wear that the piece takes before it is damaged.

## What the careers did
Urzara (Armorer 79), Veyra (100) and Elara (100) all qualify. Their worn gear sat at 85 to 110 % and never near 125:

- `field_repair._condition` returned nothing for a value above 100, so the first strike above 100 looked like "the
  piece left the list" and the next piece was taken. `batch1_neutral_102`, menus 8 to 17: Daedric Boots 80, 88, 96,
  104, then on to the Greaves.
- Only pieces below 90 % were candidates. The Escutcheon of Chorrol stood at 102 % in every list of that session.
- A piece at exactly 100 % counted as "not on the list of the hammers".
- Neither the planner nor the readiness texts say that own repairs can go above 100 %.

## Fix
One rule for all characters and drivers: the full condition is 125 % from Armorer 75 on, else 100 %; a piece is worth
a hammer 10 points below that (as before: 90). Staffs do not wear and are left alone. Paid repairs stay at 100 %.

## Live check (2026-12-28, build 404, Veyra, Armorer 100)
One `repair` in `batch1_neutral_103` (turn 114, 1,220 frames, no hammer broken, 25 left). Condition of the worn gear in the saves before and after:

| Piece | `batch1_neutral_102_t18304` | `batch1_neutral_103_t00115` |
| :--- | ---: | ---: |
| Daedric Cuirass | 91.1 | 125.0 |
| Daedric Boots | 92.8 | 125.0 |
| Dwarven Helmet | 100.8 | 125.0 |
| Ebony Gauntlets | 101.7 | 125.0 |
| Escutcheon of Chorrol | 102.5 | 125.0 |
| Daedric Greaves | 103.5 | 125.0 |
| Daedric Dagger | 107.7 | 125.0 |

The staffs in the list and the spare Daedric Boots at 70 % were left alone. Not seen live yet: Urzara (Armorer 79, a hammer can break) and Elara.

## Second live check: two copies that show the same number
Elara (`batch1_good_100`, turn 233): six of seven worn pieces reached 125.0, the worn Daedric Boots stayed at 100.1. A second pair in the pack stood at exactly 100, both rows showed "100", and nothing in the row says which one is worn: the spare pair was mended to 125. Cost: four strikes, no hammer. `better_copies` should put that pair on at the next `repair` (more than 20 points better); this is being watched.

## All three careers confirmed
- Elara: the pair of Daedric Boots at 125 went on by itself (`batch1_good_100_t00517`); all seven worn pieces at 125.0.
- Urzara (Armorer 79): all seven worn pieces at 125.0 in `batch1_knight_099_t00105`.
- Veyra: after fights the lowest piece was at 108.6 (`batch1_neutral_103_t00970`), still above full.
