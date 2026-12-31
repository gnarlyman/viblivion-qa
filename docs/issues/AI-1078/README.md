**AI Play Issue** (cause of the wedge may be on the game's side, not examined). Veyrala (`vanilla_new_evil_028`), plane of Oblivion, `81, 14779`, 2026-12-31, build 408.

## What happened
In a fight Dremora Scout `00033478` pushed her up onto a rock. She stayed wedged there and "in the air" for 33 s: `body.char_state` 2, `fall_time` growing, height going up and down between 2,297 and 2,359. After the weapon was drawn anew the sword arm did not answer any more: 196 `last_hit` steps without a blow. The session was judged stalled; the next one loaded a save and 029 has killed that Dremora since.

## Why nothing helped her
`pilot._hangs` knows only a position that does not change at all. Here it changed all the time, without a landing.

## What the records say
In 1,818 long flights the height only goes down. Going up again without having landed means wedged. `last_hit` works otherwise: 1,104 of 1,105 stretches had a blow.

## Possible rule
"Still falling, but not lower than before" counts as hanging, in the same owner (`pilot._hangs`). Not built: seen once, and loading a save was a quick cure.
