# {ID}: In a fight the healing potion is not found when it stands just above the visible rows

**Domain:** AI Play / Potions (harness code, not the game)

Reported by the user on 2026-12-28: "Veyra took multiple attempts to find a healing potion".

## What happened
`batch1_neutral_101`, fight with six Daedroths at Kvatch, steps 9811 to 9854. At 88 of 488 health Veyra opened the pack three times, turned the wheel 12 times each time, and closed it without drinking. 43 slow and 10 quick healing potions were in it.

- The strongest potion, "Restore Health" (90 health, 30 of them), was in rows 21 and 22 of the list. The pack opened at row 23.
- `combat_magic.drink` always went down first, at most 6 pages, then up at most 6 pages: back to where it began.
- After the fight Veyra wanted the quick "Strong Potion of Healing", which was in view, and got it at once.

## How often
Last 42 career sessions (14 of each character): 32 of 302 openings (11%), all 32 with exactly 12 turns of the wheel. All three characters. `batch1_knight_096`, lost to the King of Miscarcand, had four.

## Why it matters
After three misses (`DRINK_FAILS`) `duel.py` takes it that the menu gives none, and drinks no healing potion for the rest of that fight.

## Fix
- `drink` first asks `skills.bring_up` for the potion by name: one turn of the wheel, up or down. It is the helper that already finds hammers and ingredients (AI-846). This holds for healing, magicka, fatigue, water breathing, poisons and potions asked for by name.
- With a shim that does not tell the whole list, it goes on to the end of the list and back to the top.

## Evidence
- Replay of the three recorded packs: one turn of 3 rows up instead of 12 turns.
- `tests/test_play_long_list.py::test_a_healing_potion_is_found_wherever_the_pack_was_left`: 5 of 6 cases fail on the old code.

## Merged and seen in a career (2026-12-28)

PR #157; all three careers restarted on it at 16:23 to 16:29. First drink with the new code: `batch1_good_099`, steps 62 to 66, "Cure Disease": pack open, Alchemy tab, one turn of 6 rows, one click, drunk (2 to 1 left).

Still to be seen: a healing potion in a fight.
