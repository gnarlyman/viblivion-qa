**Class:** AI Play Issue. **Status:** fix written, tests under way.

## Seen
`batch1_neutral_059` (Veyra, build 397), Lake Rumare near Weye ("Go Fish"), 2026-12-27 22:14. A Rumare Slaughterfish Brood Mother (200 health) in the water. The fight ended for want of air with 58 of 368 health. She chose "Open inventory to drink instant Restore Health potion" at 26 health, and the answer was "unsafe: You are swimming, and nobody can rest or cast like that. Go to where you can stand first." She died with twelve home-brewed potions (720 health) and two strong ones in her pack.

The observation had said: "heal drinks as many as you need at once, with an enemy beside you too: the pack stops the game". In the same fight the duel itself had drunk four potions while swimming.

## Cause
`care._Recovery.run`: a swimmer gets `surface_cast` only, one tap of a self spell at full breath, never a potion. `under_fire`, the case for drinking beside an enemy, leaves swimmers out.

## How often
3,243 recorded sessions: 107 heals while swimming. Below 35% health with a potion at hand: 6, all 6 refused. Two of them died soon after (`batch1_neutral_059`, `onward_try_005`).

## Fix
`care.going_under`: swimming, nearly dead (the usual 25%, more with several enemies in reach) and with a healing potion in the pack: drink, as beside an enemy on land. Otherwise nothing changes.

Test: `test_a_swimmer_who_is_nearly_dead_drinks`.

## Not looked into
Whether she should have fought the Brood Mother in the water at all: 25 of 32 blows got through her guard.
