**Classification:** AI Play Issue (harness). Not a game bug.

**Seen:** `batch1_neutral_209` (Veyra), raw incident #426. The plan wanted Pilgrim's Grace (a power) for more Personality before a talk with Modryn Oreyn. The spell lookup listed it, and `cast` said that there is no such spell.

**Cause:** `quest_uses.to_herself` took only things of the kind "spell". Powers and lesser powers were left out.

**Fix:** they are cast like her own spells, through the powers tab. A power that works once a day and is used says so ("recharging") instead of being tried again.

**`rt_play` companion integration (`PR #436`, `596578ed`):**
- Updated `cast` wording in `src/vibqa/rt_play/minds.py` and `src/vibqa/rt_play/pilot.py` (`_in_vain`) to include powers alongside self-spells.
- Forwarded `result["hint"]` into `since_plan` for `cast` outcomes `recharging`, `no_confirmed_spell`, and `refused`.
- Verified with `test_cast_in_vain_mentions_carried_scrolls_and_planner_documents_scrolls` and `test_ai1133_ai1134_fated_wear_skipped_before_attack_and_hints_forwarded`.
