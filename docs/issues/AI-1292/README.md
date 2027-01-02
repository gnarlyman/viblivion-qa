**Classification:** AI Play issue. Not a game bug.

## What happened
Veyra (`batch1_neutral_234`, steps 739 to 755) was swimming at the surface with full air, the head out of the water and nobody near. `heal` was refused eight times with "In the water a spell works only with your head out [...] Come up for air". The session then ended as stalled.

## Cause
`care._Recovery.surface_cast` cast only the spell that was already selected. Another spell was selected (`00014D23`), and that refusal had the same word, "unsafe", and so the same wrong hint as being under water. On land the healing spell is looked up in the menu.

## How often
33 of 489 heals in the newest 110 sessions were refused in the water without a step taken, in 7 sessions. Not all of them need have this cause: an enemy near is refused the same way.

## Fix
In calm water the healing spell is looked up in the menu as on land, and then cast. No healing spell known is now "no_confirmed_spell", no magicka is "low_magicka", each without the hint about air.

Merged as #599. Proven in lab_heal1 (build 407): swimming with 0001FBB4 selected, health 448; the menu picked 000A9822, health 471. Suite 9,316 passed, 2 known worktree-only failures. Not seen in a live career yet.
