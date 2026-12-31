# The rule "ten of each" also refuses the one potion that a quest needs

**Class:** AI play (harness). Seen in `batch1_good_188` and `189` (incidents #252, #255, #257), 2026-12-31.

**What happened.** Elara was in the quest "Ghosts of Vitharn". Althel wants her arrows from the locked armory, and Bat gro-Orkul throws out whoever he notices there, so our guide asks for invisibility. The quest keeps the ruin shut. Elara carried 6 Stinkhorn Caps and 9 Motherwort Sprigs, which make invisibility, but `brew` answered "no batch": it wants ten of each. Elara searched a closed ruin for a tenth sprig for over 100 decisions.

**Causes**
1. The batch of ten is a rule for stock. `preparation._batches` used it for a potion that an open quest step cannot do without.
2. `loot` refused the arrows outright without a potion, also when there was no way to get one. Being thrown out costs nothing.
3. The guide said that talking does not help. At disposition 80 Bat gives the arrows away (INFO 00013344, `SetOwnership`), so it is no theft then. He still throws out whoever he sees (`SE32BatGroOrkulScript`).

**Fix.** `quest_guide.wants_unseen` tells whether an open step needs an unseen hand. `preparation.wanted_now` then lets one of each do, for that effect only, and puts it first. Without a potion and without ingredients `loot` runs for it. The guide is corrected.

**Tests in the game** (lab, from the save `batch1_good_188_t03474`)
- scripted: 6 potions brewed, door opened with its key, 30 arrows taken invisible (`lab_bat6`)
- scripted, in plain sight with Bat's permission: once taken, once thrown out (`lab_bat7`, `lab_bat8`)
- with the real models: brewed at the second decision, arrows in the pack at decision 37 (`lab_bat11`)
