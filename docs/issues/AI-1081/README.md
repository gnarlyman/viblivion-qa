**AI Play Issue.** Raw incident 302, `batch1_neutral_196` (Veyra), 2026-12-31 08:22 to 08:25 MST, "Taxonomy of Obsession" (`SE37`, stage 40).

## What happened
Veyra led an Elder Gnarl (`FF00B485`) some 20,000 units to Mirili Ulven, who caught it: her spell `SELpMiriliParalyze` freezes it, ends the fight and makes it a ghost that no blow can hurt. The pay waits in her house. Veyra struck at the frozen gnarl four times (`no_hit`), and then stood still: 70 of the last 75 decisions were "Observe until another move is safe". The session ended as stalled, and the save it went on from is from before the catch. 197 has killed that gnarl, so the hunt starts over.

## Cause of the standstill
After two failures a second model looks at the picture and gives a detour, a few steps around an obstacle. With an enemy near, no detour is walked, but it was kept. And while one was kept, the planner was not asked for anything. The frozen gnarl counted as an enemy, so this never ended. The list of moves was empty, and nobody was asked for a new one.

In 558 sessions of the last four days this is the only one with five or more such waits in a row.

## Fix
`RtPilot._may_detour`: one owner for "is she free to walk a detour now". The planner is held back only while she is.

## Still open
- A creature that somebody else has caught still counts as an enemy. The shim does not say that somebody is a ghost.
- The quest text does not tell that the catch is done. It is known only from a variable of Mirili's script (`GnarlCaught`).
- See also AI-1029: leading a creature on. It did follow this time, over a long way.
