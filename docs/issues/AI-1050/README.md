## What happens
With #346 a character crouches at a locked door that nobody may see them open. When the door did not open, nothing made them stand up again.

## Evidence
`vanilla_new_evil_021`, decisions 29 to 41 (2026-12-31 08:49 to 08:52 UTC): crouched before the Fo'c's'le in Anvil, 14 lockpicks broken, menu closed, then `gather`, two retreats from a Black Bear (206 and 229 units in 4 seconds each) and the fight, all with `sneaking` true. From 181 health to 15 in the fight, dead two moves later. The door also was only a shop that opens at 12:00.

## Fix
`OnwardState.crouched`: `onward.step` stands the character up before any next move is theirs. A shop that is shut for the night is waited for.
