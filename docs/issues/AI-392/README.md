# AI-392: Willpower was trained with the slowest spell

**Status: FIXED on 2026-12-24, seen live.** `shara_after_030` got the last four gains for Willpower with 14 casts of Protect. The
four gains before that took 1,057 casts of the heal.

## Seen

Practice still took 46 percent of the time of the latest sessions, at four times the speed ([AI-389](../AI-389/README.md)).
`shara_after_029` cast her heal 254, 261, 269 and 273 times for one gain each, to raise Willpower. Her Restoration was at 71 to 75.

Willpower also grows with Alteration, and that stood at 5. All three characters know Protect, an Alteration spell cast on oneself.

## What the game counts

From the master file (`SKIL`, and `fSkillUseExp` 1.5): what a rank needs grows with the rank to the power of 1.5, and each cast
adds a fixed amount.

| | Points for one cast |
|---|---:|
| Restoration | 0.6 |
| Alteration | 4.0 |

So ten ranks of Alteration from 5 to 15 need about as many points as half a rank of Restoration at 75, and each cast brings nearly
seven times as many.

## Fix

- Once Restoration is at 49, which Kvatch asks for, `practice` casts a self spell of Alteration for Willpower
  (`leveling.will_spell`).
- It goes on until Willpower has its ten gains for the level, in one action.
- Not for a class that has Alteration as a major skill: there each gain uses up the level.
- If the spell cannot be chosen, the heal does it as before.
