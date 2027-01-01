# With dead namesakes near by, a search does not name the living ones, and sunken gates "lie in the lava"

**Class:** AI play (harness), search. Seen in `batch1_neutral_216`/`217` (Veyra), Tournament of Ten Bloods, 2027-01-01 02:53-03:06 MST. Raw incident #538. Found after AI-1171 was fixed.

## What happened
Ten fighters there are called Boethia's Chosen. Veyra had killed seven and looked for the next one. Each search listed the three or four bodies near by and nobody else, so Veyra went from body to body. The save knew where the next one stood (`00025672` at -5674, -2118).

The search for "War Gate" said of most gates "it lies in the lava, and nobody gets it out again". They are placed 480 units under the floor. Walks to the open one ended down in its slot.

## Causes
1. Hits from the game data are dropped when somebody of that name was seen near by, also when the last save says that they are somebody else, somewhere else.
2. Bodies take up places in the list of eight.
3. The spot of a gate was its own position, not the floor before it.

## Fix
1. Only hits whose whereabouts nobody knows are dropped for a namesake. Bodies near by take no place from the living and come last.
2. `levers.before`: one stands on the spot that opens the gate, or in its way. The row of the search says how the gate opens.

## Open
For somebody who has moved, the save may not say in which cell (`Place.cell` 0). Then the search still shows the place where they stood at first.
