**Classification:** AI Play Issue (harness knowledge gap). Not a game bug.

**Seen:** `vanilla_new_knight_036` (Mograsha), raw incident #410, and reported by the user. Stuck for a long time at the gate of Castle Kvatch. Quest MS49 "The Battle for Castle Kvatch" stayed at stage 20.

**Cause**
- Savlian Matius' next line (INFO `0002AD77`, leads to stage 30) needs him within 200 units of mark `00026153`. Nothing told the character that.
- After "Let's move out!" he was through the door while the character waited for a plan. `follow` then ended "lost" twice at once, because an old survey still listed him as nearby.
- Archers on the castle wall drew him into the moat. He does not come back from there by himself.

**Fix (#427)**
- `play/quests/spoken.py` reads from the dialogue conditions where a person has to stand to speak. Four such places in the game data: MS49, SE03A, SE09, TG01BestThief.
- The character is told to meet the person at the mark. If a fight out of reach holds them, it is told to go to another land and come back.
- `follow` of somebody who has left becomes a `travel` to them.

**Evidence**
- `lab_sav2`: only into the chapel and back does not help.
- `lab_sav3`: out to the other outdoor area and back puts him on the mark; he speaks and the quest reaches stage 30.
- `lab_sav4` (real planner, from before the talk): met him at the mark, got the order, went on to Berich Inian for the key.

**Open:** not yet seen in a live career.

- **Seen live:** `vanilla_new_knight_037`, turns 23-36 (2027-01-01 00:02-00:03 UTC). Savlian stood at the mark, gave the gate order, and the journal moved on. The character then went to Berich Inian for the key. Savlian was back at the mark because the character had been away in other towns meanwhile; the new advice to leave and come back has not been needed live yet.
