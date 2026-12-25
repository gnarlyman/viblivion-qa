# AI-472: Poisons are never used

**Status: FIXED on 2026-12-24, seen live.**

## Seen

`onward_try_041`, decision 109. Rythe had given her Turpentine for the weapon against the Painted Trolls. She fought all of them without it.
She died when a second troll joined the last fight. All six bottles were still in the pack.

## Cause

The harness knew potions to drink and nothing about poisons. They were left on bodies and sold.

## Fix

- In a fight the best poison for this enemy goes on the weapon in hand, again after every hit. The pack stops the clock meanwhile. The
  game's question is answered with Yes.
- What a bottle does to whom is read from the game data: damage, paralysis, and scripts made for one kind of creature. Creatures that no
  poison harms are left out.
- A bottle has to cost the enemy at least 10 health, and the enemy must have at least half of what it costs left.
- Such poisons are picked up and not sold. The others are goods as before.
- Practice fights use none.
- Such an enemy is shown with the bottles she has for it, what they cost it, and that they go on the weapon by themselves.

From the game data: Turpentine costs a Painted Troll 20 to 250 health by the level at which one gets it, and nobody else anything. Hers
costs 50 a bottle, 300 together. When she died the two trolls had 69 and 161 left.

Live: `onward_try_043`, decision 23. The same two trolls together. All six bottles went on the katana, each hit took 50 health on top of the
blow, and both trolls died. She had 88 of 236 health left.

`poisons.py`, `duel.py`, `combat_magic.py`, `loot.py`, `market.py`. Tests: `tests/test_play_poisons.py`.
