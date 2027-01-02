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
