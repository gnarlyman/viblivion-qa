## What happens
`batch1_neutral_226` (raw incidents #682, #683), The Collector, Fanacas `00016641`. Veyra walked to the floor plate `0004F38F` (590,-766,-127) and back through the falling blades three times (turns 30519, 31197, 32078). Each time the result said "the plate in the floor opened Iron Gate". Each time the gates stayed shut, and the walk ended at another gate with "No lever for it is known here".

## Cause
- The plate (`FanacasTrigPressurePlate01SCRIPT`) works once: it sets `activated` to 1 and has no `onReset`. The two gates it works, `0004F392` and `0004F393`, do have an `onReset` and shut again when the place is reset.
- So on a second visit nothing opens them. What lies behind, with the statue `00017378`, cannot be reached. This is how the scripts of the original game are written (read from `Oblivion.esm`), and no fault of the engine.
- Evidence: gate middles were at rest height (-4.8) the whole session, also after 151 frames 35 units from the plate. In `batch1_neutral_219` both were seen sunk (-191.8).
- Our side: whoever steps on a plate counts as having opened its gates, whatever they do.

## Fix
- `levers.Gate.once`: read from the script whether a plate works a single time. In the whole game that is this one plate with its two gates.
- A gate seen shut more than half an hour (game) after its plates were stepped on counts as shut for good, and its plates as none.
- `known_shut` names that gate instead of the next one that can be opened but leads nowhere.
- What was found behind it is kept in the stash ledger, so a survey from afar says it is lost.
