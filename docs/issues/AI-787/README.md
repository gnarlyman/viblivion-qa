# AI-787: Lunges at the foe and no blow follows

**Type:** AI Play / Combat. **Status:** fixed by [#74](https://github.com/gnarlyman/viblivion-qa/pull/74), compared in the game. Reported by the user on 2026-12-26 from Elara's climb to the Sigil Stone (`batch1_good_019`).

**Seen:** after a block she leaps forward as if for a power attack, and no blow is to be seen.

**What it is not:** the button is not pressed too early. The game started an attack for 249 of 251 presses in that session, and for about 99% of 4,129 in 60 sessions.

**What happens:**

- A power attack takes about 50 frames (0.8 s) from the press to the blow. For more than half a second of that the sword is out of the picture in first person.
- In four of ten cases the game first makes a plain swing (blow at frame 25 to 35), and the power attack only after it (at about 65).
- When the shield throws the foe off balance, it stands still that long: 92 to 99% of those blows land. A Flame Atronach and others are not thrown off balance. They step back 30 to 55 units while she winds up.
- She did not keep up. While her own blow was still to come, a rule made her step back out of the foe's next one, so the blow fell short. About one power attack in five ended out of reach.

| Distance at the blow, past her reach | Blows that land |
|---|---|
| 40 to 140 inside | 81 to 95% |
| at the edge | 52% |
| 20 past | 31% |
| 40 past and more | 5 to 10% |

**Stepping back saved no health.** Recorded fights, foe winding up as well, same distance at the press (20 to 60 inside her reach):

| | Steps back | Does not |
|---|---|---|
| One foe | 66% land, 2.6 health lost (285 blows) | 85% land, 2.3 lost (84) |
| Two foes | 54% land, 4.4 lost (117) | 70% land, 1.2 lost (20) |

**Fix, for every character:** while her blow is on its way she stays with the foe: a step forward from 40 units inside her reach, a run beyond it. Only when the blow has come down does she step back. A plain swing with the power attack still behind it does not count as the blow. When two more bites could kill her, she steps back at once as before (`duel.stay_with`, `HELD_BLOW`, `BLOW_IN`). `VIBQA_DUEL_SWING_THROUGH=0` switches the rule off.

**Compared in the game:** six fights with enemies who block, from the same saves, three rounds (`sw7_*` to `sw9_*`), added up.

| Version | Blows after a block that land | All blows that land | Health taken for each point lost | Kills |
|---|---|---|---|---|
| Before | 165 of 206 (80%) | 66% | 1.66 | 33 |
| Follows through | 155 of 189 (82%) | 75% | not noted | 33 |
| And strikes when a second foe is there | 151 of 178 (85%) | 78% | not noted | 38 |
| And steps out after the blow | 133 of 146 (91%) | 76% | 1.76 | 37 |

The last version, with all three rules, stays. An earlier round against one Dremora had shown no gain (52 of 53 before, 47 of 61 after): the fault comes and goes, and needs many fights to be measured.

**Tests:** `tests/test_duel_chase.py` (stays, steps back after the blow, steps back when nearly dead, and the old behaviour with the rule off).
