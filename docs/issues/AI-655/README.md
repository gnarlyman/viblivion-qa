# AI-655: A spell one row below the list could not be chosen

**AI Play / Menus** · fixed in code and tests, not yet seen in the game · found on 2026-12-26 in `rt_life_23`

Mazgra wanted to heal, and got `no_confirmed_spell` three times. "Heal Minor Wounds" was one row below the visible part of the list. A list moves by whole rows and rounds down, so the small drag snapped back. The second drag went to the end of the list, past the row.

**Fix:** after a drag that snaps back she drags three times as far. After passing the row she takes half. Then she uses what the drags so far have moved. At most 8 drags. This holds for every list: spells, wares, the pack.

Tests: `tests/test_play_menu_gear.py`.
