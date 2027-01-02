# A search for a wild creature does not know where wild creatures live

**AI play issue.** Found by `@claude-lead` in `batch1_good_244` (Elara, "Taxonomy of Obsession"), which ended `stalled` in the water of Madness, 2027-01-02 10:25 MST.

## Seen
- The quest wants a living Baliwog led to Mirili Ulven. From step 176 on: 21 or more surveys for "Baliwog", "Venemous Baliwog", "Baliwog Patriarch", "Baliwog Matriarch", "Baliwog Polywog". The answers: Smoked Baliwog Legs in houses, and dead Baliwogs.
- The one living Baliwog that came (FF015ECF, step 199) was killed. Three dead ones lie around Highcross.
- The last ten decisions are surveys. End: `stalled`, at 519 of 519 health.

## Causes
1. The game places most wild creatures by a levelled list (LVLC), and such a list has no name. `World` keeps only things with a name: 1,335 creatures placed by name, 0 by a list. So "where do Baliwogs live" has no answer under the open sky.
2. Nothing says how a creature is led: it follows who it attacks. Mirili casts when it is nearer than 768 units to her (`SE37MiriliCommandSpellScript`).

## To do
- The search knows the places of levelled lists, with the names of what they bring.
- The guide of the quest says: do not fight it, let it follow, walk to Mirili.

## Fixed in #611 (not seen live yet)
- New module `haunts`: 7,524 places of levelled lists, with what each brings at the level of the character. A search without a living one in sight names the nearest likely places first.
- Checked on six recorded sessions: a creature stood at 168 of 170 places called sure, and at 196 of 198 in all.
- From the place where Elara gave up: four places, the first about 5,200 units away and sure.
- The guide says how a creature is led to Mirili.

To watch: Elara's "Taxonomy of Obsession" in a session that starts after 10:38 MST.
