# "Try somewhere else" is the wrong answer when the game refuses to wait because of an enemy

**Domain:** AI play (harness). Not a game issue.

## Seen
`batch1_good_232` (Elara) in Hale wanted to wait until 10 for Pyke. `wait_hour` with `until` was refused six times (turns 1774-2981). The game said "You cannot wait when enemies are nearby"; our hint said "The game does not allow waiting here. Try somewhere else." They went from house to house and into the lake for about three minutes.

## Cause
`chores.wait_until` did not ask `foes.hint`, which knows who keeps the game from it and how far away is far enough. `care.wait_hour` and `_wait_or_mend` had their own texts for the case without a name.

## Fix
One answer for all three, `foes.no_wait`: who it is; else the game's own words when it is no enemy (trespassing, under water, in the air); else that an enemy is within 3,000 units outdoors or 2,000 indoors (`fHostileActorExteriorDistance`/`InteriorDistance`, `ProcessLists::AreHostilActorsNear`). In a fight the wait menu is not opened at all.

## Open
In the first three refusals nobody alive in our list was nearer than 4,151 units. Who the game counted there is not known.
