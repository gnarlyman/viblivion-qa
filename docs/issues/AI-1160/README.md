**AI play issue.** Seen live in `batch1_neutral_214` / `_215` (Veyra).

**What happened:** Veyra spent turns 1-130 of session 215 on "Restoration Training", going back and forth between Bravil, Cheydinhal and Kvatch for Marz and Ohtesse. Both are gone for good. `Knights.esp` runs `OhtesseRef.disable` when the chapel of Cheydinhal is attacked, Marz goes with the chapel of Bravil, and no script switches either back on. Urzara's save is the same.

**Cause:**
1. `opportunities.quest_leads` offered the training on skill alone, never asking whether anybody can still begin it.
2. A survey for somebody who is out of the world spoke of scenery or ways out.

**Fix:**
- `whereabouts.not_in_world(name)`: one owner for "everybody of this name is dead or switched off".
- `quest_guide.beyond(entry)`: reads the new keys `begun_by` / `lost_without` (all 21 trainings). The leads list leaves such a quest out, the guide says "Lost: ...", `quest_news.stuck` counts it.
- A survey for such a person says so plainly.

**Checked on the newest saves of all six careers:** lost for Urzara and Veyra, still open for the other four.

**Open:** other quests do not name who can begin them yet.
