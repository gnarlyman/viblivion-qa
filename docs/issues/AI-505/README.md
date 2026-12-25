# AI-505: sent out of the Bruma Gate by a scratch from long ago

**AI Play / Fighting** · fixed in `src/vibqa/play/session.py`

## What happened

`shara_after_067` had joined Captain Burd for the Bruma Gate, the next step of the main quest. Inside, her attack on a Flame
Atronach was refused: "took 52 HP from you while losing only 0% of its health. It is too strong for you now." She left the gate
and put the main quest off.

The memory was wrong from the start. It came from `shara_after_026`:

- She had already killed three Flame Atronachs there.
- The fourth had 12 percent of its health left when that fight ended as "unreachable". Others had cost her the 52 health.
- It died in the next fight, together with another enemy. Only the one she attacks was counted as beaten.
- She had 219 health then and has 277 now.

## Fix

- A fight with an enemy that cannot be reached says nothing about its strength.
- One lost exchange with a kind she has already killed is not remembered. A death is.
- Whoever dies in a fight with somebody else counts as beaten too, and the memory of it goes.
- A remembered loss only counts while it is at least a quarter of her full health now.

The advice in the fight itself ("you are losing") stays as it was.

Tests: `tests/test_duel_chase.py` (three new ones on what is remembered).
