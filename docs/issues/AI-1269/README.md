# A spell of hers opens the door, she has no pick left, and she "activates" it instead of casting

**AI play issue, minor.** Found by `@claude-lead`.

## Seen
`vanilla_new_knight_065` (Mograsha), Castle Chorrol, 2027-01-02, steps 884-891. Door `0002BA0B` (very easy lock) stood
between her and a guard. She had no lockpick and the spell "Minor Latch Crack", which opens it at once.
- Step 885: `activate`, "only a lock is in the way, and nobody minds". The game: "You need a lockpick or the key."
- Steps 887 and 889: two more walks to the same door (1,335 and 571 frames).
- The note at the crosshair named the spell. The walk's hint spoke of picks only.

## How often
One door in the 958 newest sessions. With picks in hand the same case came up at 28 doors she activated: there the lock menu
opens and Auto Attempt uses the spell.

## Two halves
1. `play/locks.py` (`@claude-lead`): `_by_hand` names the spell or scroll; without a pick no text speaks of Auto Attempt.
2. `play/onward.py` (`@agy-lead`'s lease): both places that answer `{"type": "activate"}` with "only a lock is in the way, and nobody
   minds" should answer `{"type": "cast", "item": <name>}` when `locks.picks_carried(session) == 0` and
   `locks.opener(session, level)` gives a spell.
