**AI Play Issue.** Incident 112, `batch1_neutral_165`, Vitharn Bailey, "Ghosts of Vitharn" (SE32).

**Seen:** Veyra carried Desideratus' Doll for some 2,800 turns and looked for a furnace, a fire and for ghosts to give it to. Walks to ghosts ended "stuck" at the door `000150D0`, which says "The door is held shut by a supernatural force."

**Cause:**
1. `SE32FlameScript` on the Braziers `000952F4` (bailey) and `00072BD2` (mausoleum) takes the doll and asks "Do you want to put the doll in the fire?". `quest_uses` skipped every script that asks for a carried thing.
2. The door `000150D0` opens only from stage 200 on. No route knew that, so the furnace in Ebrocca and the ghosts parked outside the walls between two scenes (y = -54,000) looked reachable.

**Fix:** uses with a carried thing and the answer to give (`quest_uses.offers`), doors held by a quest's stage (`told.held`), and travel faces the thing. All read from the game's scripts.

**Checked:** lab `lab_doll3`: one travel, one activate, "Yes", quest notice.

**Open:** see Veyra finish the quest with it in the career.
