# AI-519: Fourteen healing potions, and it cast for 7 health

**AI Play / Healing** · fixed in `src/vibqa/play/care.py`, `src/vibqa/play/combat_magic.py`, `src/vibqa/play/skills.py`

## Seen

`life_01_050` fled from the Gatekeeper with 27 of 277 health and fourteen potions of its own brewing. For 50 decisions
(199 to 250) it did not get back to its feet:

1. **`heal` did not find them.** With an enemy more than 276 units away and health critical, `heal` took a path that only looks at
   the first screen of the pack. The potions were further down, so it cast Heal Minor Wounds for 7 health (201, 202).
2. **Slow potions were drunk one at a time.** They heal over time and up to four work at once. `heal` stopped after the first
   ("effect_active"), so it opened the pack by hand: ten decisions for four potions (209 to 218).
3. **The notice of the fifth.** "You cannot drink any more potions right now" stayed open. It ended a fight at 109 health (167) and
   took two decisions each time.
4. **The locked gate.** `retreat` named the gate beside it as the way out, and `go_to` then refused it because it needs a key.

## Fix

- With an enemy within 1,200 units, `heal` drinks from the paused pack and scrolls to the potions.
- It adds up what the potions at work will still restore, and drinks until that is enough, four at most. Then it says so.
- The notice is closed at once.
- `heal` after a drink is not counted as a failed cast, so it is not refused.
- `retreat` names only a door to another place that is not known to be locked.

Tests: `tests/test_play_care.py`, `tests/test_play_combat_magic.py`.
