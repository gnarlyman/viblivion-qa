# AI-293: attack spells used up the magicka needed to heal

- **Domain:** AI Play / combat magic (`src/vibqa/play/combat_magic.py`, `src/vibqa/play/skills.py`)
- **Status:** Harness fix in place; live check pending.
- **Seen in:** Haiku v17bq, `20261219_055513_1932`, model turns 192-204 (build 135, goal `kvatch_gear`). The run ended with the player dead.

## What happened

- On the road to Anvil, Haiku attacked a Timber Wolf (60 health) with style `guarded`.
- The attack cast Cold Touch three times, 9 damage each, and took magicka from 78 to 10. It swung the sword once. The exchange cost 64 HP for 51% of the wolf.
- Haiku had no healing potions. With 11 magicka it could not cast its heal (12), so retreats and refused heals followed until the wolf killed it.

## Fix

- `combat_magic.heal_cost(session, rows)` records the cheapest restorative self spell seen in the magic menu as `session.heal_cost`. `care.retreat_healing` records it too when it prepares a heal.
- `combat_magic.prepare` only picks a damage spell with `cost <= mp - heal_cost`, and returns `reserve` with the spell.
- `skills.attack` casts only while `mp >= cost + reserve`; otherwise it fights in melee.

## Verification

- Test: `tests/test_play_combat_magic.py::test_an_attack_spell_leaves_magicka_for_one_heal`. With Heal 12 and Cold 26, 30 magicka is refused and 40 is chosen with `reserve` 12.
