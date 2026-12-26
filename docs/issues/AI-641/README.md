# AI-641: Levels gave +2 only, as half of the skill gains counted for full attributes

**AI Play** · fixed, not yet seen in the game · reported by the user on 2026-12-26

Mazgra's level 13 gave three bonuses of +2 or less. Levels 11 and 12 were no better:

| Level | Strength | Intelligence | Speed | Agility | Gains that counted for nothing |
|---|---|---|---|---|---|
| 11 | +3 | +2 | +2 | | 13 (Endurance, Willpower) |
| 12 | +2 | +2 | +3 | | 9 |
| 13 | +2 | +2 | | +2 | 9 |

**Causes:**
- Endurance and Willpower are at 100. Heavy Armor and Block still count for Endurance, so those gains are lost.
- The rule for levels knew ways to raise Endurance, Strength, Willpower and Intelligence only.
- While a quest was under way the plan for the level waited. In a life of their own there is always one.
- Shara cast a shield spell for five minutes, 149 times, for a Willpower that was at 100.

**Fix, for every character:**
- The level is built for attributes that can still grow and that something raises. Speed is one of them now.
- On the open road she jumps while she runs, when the way is straight and even, nobody is near and she has stamina to spare. Each jump trains Acrobatics, a minor skill. At rank 14 that is 45 jumps a gain, and it costs no time (`leaps.py`).
- No practice for an attribute that is full.
- An enemy counts as weak, and is fought with the practice weapon when the level needs it, by its share of her own health. The limit was 90 health, and hardly anybody at level 13 has so little.

**Open:** Agility. Marksman is at 5, and a gain takes about ten hits, but the harness cannot use a bow yet. Five lessons would cost 350 gold.

Tests: `tests/test_play_leaps.py`, `tests/test_play_leveling.py`.
