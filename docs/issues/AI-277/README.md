# AI-277: AI play agents could not judge or seek better gear

_Formerly H-474._

**Domain:** Harness / QA Runner & Scripts / AI play gear
**Status:** Harness fix in place; live check pending (DeepSeek `20261218_233931_0d79`, Haiku `20261218_233932_979d`).

## Problem

- **Weapons and shields:** the AI-276 fight lab showed that a level-5 Crusader loses to Boars and Mountain Lions mostly on damage. A Steel Shortsword at 67% condition did about 3 per swing. The agent was never told a weapon's damage, so it could not tell a better weapon from a worse one. Its shield was a Fur Shield (base armor 2); an Iron Shield has 12.
- **Durability:** before this change the agent saw an item's condition only in these places:
  - In inventory, loot, Barter and repair menus, each row's `stats.condition`, read from the screen.
  - The `gear_broke` and `broken_gear` notes, when a worn item fell off at 0% condition.
  - `belongings.maintenance`, which gives the condition at the last save for single worn copies only.
- **Repair advice:** the broken-gear hints suggested a Repair Hammer. The play guidance now says a broken (0% condition) item needs a paid smith repair.

## Change

- **Weapon catalog:** `apparel.load` parses WEAP DATA for skill, two-handed, base damage, speed and health. It gives each weapon a `rating` (damage × speed).
  - Checked against Oblivion.esm: Steel Shortsword 9 × 1.2, Silver Longsword 14 × 1.0, Iron Shield armor 12, Fur Shield 2.
- **`gear_priorities`:** the game view now lists gear in this order, and adds a `check` hint only when something can be improved:
  - `1_weapon`: what the agent wields, and better carried weapons.
  - `2_shield`: the shield worn or carried, or a note that a two-handed weapon rules one out.
  - `3_armor`: bare slots and armor of the wrong kind.
- **Weapon rows:** inventory, loot and Barter weapon rows get a `compare` with `rating_change` against the wielded weapon. They also carry the `two_handed`, `weaker_skill` (skill rank) and `broken` (smith) flags.
- **Hints:** `shield_not_worn` and `gear_broke` now say to pay a smith (Repair in their dialogue).
- **Prompt:** `driver_clean.txt` states the weapon, shield, armor order.
- **Lab:** the lab's shield option equips an Iron Shield (`000733ED`).

## Not covered

- Live condition of carried items outside menus.
- Damage after skill and condition scaling. `rating` is base damage only.

## Tests

The tests are in `tests/test_play_apparel.py`:
- `test_gear_priorities_put_the_weapon_first_then_the_shield_then_armor`
- `test_weapon_rows_in_loot_and_barter_are_compared_with_the_wielded_weapon`
- the updated shield hint test

Full suite: 2622 passed. Ruff is clean.
