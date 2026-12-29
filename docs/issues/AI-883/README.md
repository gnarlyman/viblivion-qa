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
