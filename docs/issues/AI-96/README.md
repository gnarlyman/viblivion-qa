# AI-96 · Nearby skill books and partly developed skills were missing from local advice

_Formerly H-290._

**Harness / QA Runner. Fixed locally.** A game object can offer a one-time lesson. The old observations showed a title without its skill, and requests for minor training omitted accessible books. The [training catalog](../../../src/vibqa/play/advancement.py) reads the skill index in a plain ten-byte BOOK record. The build 135 master gave 110 teaching records. The [opportunities query](../../../src/vibqa/play/opportunities.py) joins live loaded copies to the current build's class, saved skills and chosen attributes. A passive suggestion needs an unfinished minor goal and a quiet opportunity. If no book, affordable trainer or useful brew is suggested, it can instead identify the most advanced relevant minor skill at least halfway to its next rank. Use and safety remain the driver's decisions.

A placement alone cannot establish permission. The lead asks for an exact target with a clear live crime indicator and for reading in place. Opened titles are remembered by base record along the earned branch. An opening fade after a delivered activation can suppress a repeat, but no rank is credited until verified. The audit and live validator now use the same set of visible references. The earlier audit rejected `L5_terra_25` decision 0 because the book was named by the local suggestion and missing from the shorter nearby list.

### Build 135

From `L5_terra_18_t00702`, Terra checked opportunities and approached the listed book in `L5_terra_21`. At turn 207 the target was `00060902` with a clear warning. It [opened the book](read.png) and chose Exit at 209. Both inventory comparisons were unchanged. `L5_terra_21_t00211` (`a4c6c84005fa`) confirmed Armorer 12 to 13 and Endurance contributions 4 to 5. Still level 1, five major gains and 86 gold. `L5_terra_22_t00053` independently showed the same gain despite a transient menu. Only one gain belongs to either branch.

[Catalog controls](../../../tests/test_play_advancement.py) exclude ordinary books, bad lengths and flags. [Opportunity tests](../../../tests/test_play_opportunities.py) cover known crime, duplicate titles, an unrelated menu, missing key delivery, major skills, irrelevant skills and pursuit. [Audit controls](../../../tests/test_play_breadcrumb_audit.py) exercise three driver formats with and without a disclosed reference.
