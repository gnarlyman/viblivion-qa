# AI-410: Changing weapons between fights in the middle of a flight

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

The user: "why does shara_after_041 switch its weapon back and forth before each fight".

She fled from the shrine of the Mythic Dawn with Baurus's Akaviri Katana. Before a fight with a lone pursuer the harness gave her a
Rusty Iron Dagger or a Steel War Axe, and after it the katana. In the last fight, against five guards at once, she had the axe. One of
them took 48 swings, and she was hit 67 times.

## Cause

Two rules, both on purpose:

- **Training.** A lone weak foe is fought with the weapon whose skill the next level needs, because each blow trains the same and a weak
  weapon lands more of them. "Lone" meant that no other enemy already after her was within 1,200 units. The next pursuers were 1,448
  and 1,931 units behind.
- **Sparing the level.** When a rank in Blade would end the level before its bonuses are earned, she took the other weapon, in every
  fight. Her level was at that point, so she had the axe against the five guards.

What the training fights gave, in all recordings:

| Another enemy who would attack | Fights | Blows given in each | Health lost in each |
|---|---|---|---|
| None | 106 | 10.7 | 7 gained |
| Within 1,200 units | 21 | 5.0 | 21 |
| 1,200 to 2,000 units | 28 | 6.8 | 8 |
| Farther | 10 | 9.5 | 2 |

## Fix

- The training weapon is taken only when nobody else who would attack is within 2,000 units, whether they have noticed her or not. Who
  would attack comes from the master file, as in [AI-409](../AI-409/README.md). Deer and other timid animals do not count.
- To spare the level she takes the other weapon only on the same terms, in good health, and when a rank in Blade is near enough to
  come from this one fight. Otherwise she draws her best sword.

## Checked

`tests/test_play_enemies_near.py`: a bandit at 1,480 units, one at 2,400, a boar, a deer, a guard, and five enemies at once.
