# A trial of not fighting back is failed, and not found again

**Class:** AI Play Issue. Not a game issue.

**Seen:** `batch1_knight_142` (turns 4740-5287) and `batch1_knight_143` (turns 76-250), Nature's Fury (Knights of the Nine). Kynareth's bear attacks, and whoever stands there for 15 seconds without striking it passes. Urzara's plan said so: "Endure the guardian's blows without retaliation". The trial was failed, and then the bear was killed as well, which costs infamy. Elara (`batch1_good_145`) passed only because thinking took up the 15 seconds.

**Cause 1:** `listen` ends with "danger" after 0 frames when an enemy is near. The plan has no way to say "stand still and take it", so the next choice is to retreat or to attack.

**Cause 2:** afterwards the way back is not found. The engine keeps the quest at stage 30 after Avita has renewed the trial, and the mark for the grove counts at stage 20 only. `survey "Grove of Trials"` finds nothing: that name stands only in the journal.

**Fix**
1. `listen {"endure": true}`: stay and do not strike while an enemy is near. It ends when the quest moves on, when health gets low or when nothing comes.
2. A search for words that stand in the journal of just one open quest shows where that quest goes on.
