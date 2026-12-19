# AI-302: a magicka potion was never drunk to pay for a heal

- **Domain:** AI Play / combat care (`src/vibqa/play/belongings.py::advise_injury`, `driver_clean.txt`)
- **Status:** Harness fix in place; live check pending.
- **Seen in:** Haiku v17ca `20261219_091841_baf1`, build 135, goal `kvatch_gear`. It died near Fort Strand at t952.

## What happened

- Two Bandits, about 270-365 units away and 125 units above. Haiku had no healing potions, and the Wither, Helljoint and Witbane diseases were draining its attributes.
- From t876 it chose `retreat` (often `heal=true`) or `heal` 12 times. Its magicka fell to 0.4, so no heal could be cast. Its HP went 23 → 0.
- It carried two Weak Potions of Sorcery (Restore Magicka 50). `injury.magicka_potion` named them, but the prompt said only "Consider using it before the next attack. It cannot directly heal a wound." Haiku never drank one.
- From t925 the trapped alert said to fight, but by then it had 8 HP.

## Fix

- `advise_injury` receives the known heal cost (`session.heal_cost`). When current magicka is below it, `injury.magicka_potion.then` says: "Your heal costs N magicka and you have M: it cannot be cast. Drink <potion> now (open inventory, Alchemy tab, select it), then heal."
- The prompt now says a magicka potion pays for a heal: drink it, then heal.

## Not addressed here

- It entered bandit country with no healing potions (a recurring Haiku pattern).
- Backing away from ranged foes keeps you in their line of sight.

## Verification

- `tests/test_play_belongings.py::test_magicka_reminder_needs_danger_low_magic_and_a_verified_instant_potion` covers the `then` line, and checks there is none when the heal is affordable. Full suite: 2653 passed; ruff clean.
