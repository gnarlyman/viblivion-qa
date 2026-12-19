# AI-109 · Treating a later walkthrough step as an accepted assignment

_Formerly H-303._

**Harness / QA Runner. Fixed locally.** In `L5_terra_30` build 135 [Maglir](maglir.png) offered only Rumors, Persuasion and Goodbye at decision 240. The [active tab](active.png) showed Pilgrimage. Terra pursued Brenus Astis' Journal in Fallen Rock Cave. Decision 318 found no matching name. A general search at 321 returned eight journals from other areas. Terra followed the route to Brief Journal outside the cave and returned. Its handwritten objective in the note persisted through decision 359.

The QA copy of the master defines the book as `0002A577`, initially disabled at placement `00037A69`. The Unfinished Business stage 40 result enables it when Maglir hands over his contract. The previous [guide](../../../src/vibqa/play/walkthroughs/field_training.txt) failed to spell out the dependency. The design keeps those facts in the reference guide. No quest ID, coordinates, watch or marker enter the driver logic. The index continues to exclude disabled placements.

`L5_terra_35` resumed `L5_terra_30_t03809` (`4b8e2720fceb`) with the new guide and remote item hint. Terra checked the active and current tabs, searched briefings, then left the cave at decision 35. It spent dozens of decisions making those checks. That retry preceded the saved journal integration.

[Journal lookup](../../../src/vibqa/play/quest_log.py) reads the earned save, verifies the digest and maps logged entries to the supplied master. `consult journal` searches by title. A guide heading exactly matching one quest receives the latest known entry or an explicit absence scoped to that save. Plugin-only entries and newer unsaved instructions can be missing. This is historical evidence. It cannot prove current availability.

Reopened `L5_terra_30_t03809` and verified no Unfinished Business entry. `L5_terra_08_t00488` reports the instruction to speak with Vilena, `L5_terra_10_t00677` records Maglir's handover, and `L5_terra_33_t01624` reports the final shopkeeper conversation. [Parser controls](../../../tests/test_play_quest_log.py) and [integration controls](../../../tests/test_play_new_game.py) exercise unresolved entries, ambiguous titles, unrelated active quests, absence and stale or unreadable evidence.
