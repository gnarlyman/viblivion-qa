**Class:** AI Play Issue (harness).

## Seen
`vanilla_new_evil_083` t555-566, Lake Rumare, quest "Go Fish": a Rumare Slaughterfish Brood Mother bit Veyrala eight times, none of them blocked. At the top of the water, with 46 and then 8 of 319 health, 33 to 55 magicka, the healing spell selected and about five seconds between two bites, `heal` was refused five times ("unsafe"). Then she died.

## Cause
In the water a cast needs `danger.assess(...)["in_danger"]` to be false. On land a character at 15 percent health gets one heal even beside a foe, and at 35 percent when none is in striking range (`last_stand`, `emergency`). Both leave swimmers out.

## Change
The same shares count at the surface (`care._Recovery.at_last`). One cast at a time, as on land.

## Open
- No blow of the fish was blocked ("block_attempts": 14, "blows_blocked": 0): does a shield work under water at all?
- She went after the next fish with "attack" at 8 health.
- After the bites she was lifted to 170 units above the water, `in_water` 0 and `swimming` 1.
