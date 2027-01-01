# A cave door of Oblivion is called a "local gate", and where it led is not said afterwards

**Class:** AI play (harness), `play/vision.py` (`door_context`).

## What happened
`vanilla_new_good_051`, build 417, gate near Anvil, 2027-01-01. Brienne took the door "Nether Tunnels" (`0009BDDE`, Wastes of Oblivion) at step 197 and came out in The Scratch Paths, where she had come from. At step 233 the plan was to "explore the untried Nether Tunnels route". She walked 30 seconds to the same door, went through it and was back in The Scratch Paths.

## Cause
The game draws by lot where such a cave door leads. The harness learns it on the way through (`stash.lots`), and the route search uses that. The text for the character does not: these doors count as doors without a destination, and were shown as `passage: local gate`, before and after.

## Fix
`door_context` uses what was learned: the place behind the door, and that it was visited. Before that it says that the place is drawn by lot.

**2027-01-01, #475 merged.** `vision.door_context` uses the learned doors. With the real map `0009BDDE` now says "The Scratch Paths, visited". Not yet seen in a live career.
