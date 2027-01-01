# The thing that a quest wants used somewhere is never looked for, and its locked case stays "a crime"

**Classification:** AI play issue (data reading and rule gap), not a game issue.

**Seen:** `batch1_neutral_223` (Veyra, true neutral), 2027-01-01, steps 129 to 222. Sheogorath's quest stands at stage 40 ("find a way to create an infestation of vermin"). Veyra knew from the plan that the Olroy Cheese in the Border Watch Inn is needed, went to its display case again and again with the Skeleton Key, and was told "To pick this lock is a crime. Look for its key, or for another way." `travel "Sheogorath"` led to the god in the Shivering Isles, twice. Incidents 653 and 188.

**Cause:**
1. Only the script of the cooking pot names the cheese. It asks a question and remembers that in a variable of its own (`messageOn`); `quest_uses.offers` gave up there. Even where it read such a thing, nobody looked for it while it was not yet in the pack.
2. The lid of a display case is a door without another side. The rule for picks asks where a door leads.
3. Without a known step, the quest's title was looked up as a name.

**Fix:** see the PR. Checked in `lab_chs3` from `batch1_neutral_223_t03821`: three travel orders by the quest's title got the cheese unseen, and the pot took it (stage 47).
