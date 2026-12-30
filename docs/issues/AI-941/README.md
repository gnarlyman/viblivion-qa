**AI Play Issue** (missing action; all characters)

**Seen:** `batch1_neutral_134`, `batch1_neutral_135`, Sheogorath's Palace. Sheogorath gives Veyra the power Summon Haskill: "Go ahead. Summon him. He loves it." For two sessions Veyra asks him and Haskill (`greeting_only`), listens, and walks between them. The plan says "Demonstrate Summon Haskill", and a try to `wear` the power fails. The main quest of the Shivering Isles stands still.

**Cause:** no action casts a spell because a quest wants it. The journal text shown is also that of stage 5 ("I need to report to Sheogorath"), because the furthest stage wins over the newest entry (AI-438). The newest entry, stage 3, names the spell.

**Fix:** the game data say it. The result script of an answer gives the player a spell and sets a stage of a quest (`player.addspell SELpSummonHaskill`, `SetStage SE04Shell 3`). `quest_uses` reads these spells, when all they do is run a script on the caster. New action `cast {"item"}` for them, for every driver. While the current journal entry names the spell, `next` says to cast it. Rewards such as Manipulate Weather can be cast, but nothing asks for them.
