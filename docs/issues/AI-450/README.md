# AI-450: An accusation that costs nothing was put off twice

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`onward_try_038`, decisions 86 to 96, Canvas the Castle. She had all the evidence, asked Chanel "Accuse", declined, left, read the journal,
came back, declined and left again. The third time she accused, and Chanel confessed. The choice had said: "Below 70 they hold back. If you
are not sure of it, give another answer for now, choose Persuasion".

## Cause

The confession needs a disposition of 70. She is shown somebody's disposition only on the persuasion screen, which she had not opened. So
the hint warned her without knowing whether it applied. With the evidence at hand and less than 70, Chanel says only: "I do not trust you
enough to speak true my motivations." That costs nothing, and she can be asked again.

## Fix

When the disposition is not known, the hint looks at the answer that comes below the limit, with the quest where it stands. If it costs no
disposition, it says so: choose it now, and use Persuasion only if they hold back. Without the evidence the same choice costs 20, and there
the old advice stays.

`dialogue_gates.annotate`. Test: `tests/test_play_dialogue_gates.py`.
