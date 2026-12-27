# AI-772: Four sessions ended with an error in front of a mine

**Type:** AI Play / Fight memory. **Status:** fixed in code and tests. PR [#70](https://github.com/gnarlyman/viblivion-qa/pull/70). Found on 2026-12-26 in `batch1_neutral`.

**Seen:** Veyra had fought her way out of Rickety Mine. Then `batch1_neutral_006` to `_009` ended with `KeyError: 'you_lost'`, and the career stopped.

**Causes:**
- A bowman with 16 health drank a healing potion in the fight. The harness took him for a creature that heals faster than she can hurt it, like a troll (AI-349), and remembered that for all Bandit Bowmen.
- Such an entry has no numbers of what the fight cost. The warning at a door that leads to a place of such enemies wants them, and the session ended.

**Fix, for every character:**
- The warnings say "healed back as fast as you could hurt it" when there are no numbers (`PlaySession._how_it_went`).
- Only creatures count as healing too fast. People drink a potion or cast a spell, and that runs out.

**Note on the test run:** the three characters of `batch1` get only the first part, which ends the error. The second changes how they judge enemies, so they play without it.

**Tests:** `tests/test_play_retreat_chase.py`.
