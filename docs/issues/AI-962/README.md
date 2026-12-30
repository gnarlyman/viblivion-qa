# A quest's spell for somebody else is never cast (Lay Hands on Kellen)

**Class:** AI Play Issue. Not a game issue.

**Seen:** `batch1_good_147` (turns 70 and 75) and `batch1_good_153` (turns 12 and 15). Elara prayed in the Chapel of Stendarr and has Lay Hands. `cast` answers "No open quest gave her a spell called Lay Hands". Stendarr's Mercy stays at stage 50, and with it the Gauntlets of the Crusader. Incidents 88, 90, 92, 93.

**Cause:** `play/quest_uses.py` `_gifts` knows only spells that (a) an answer in a talk gives and (b) act on the caster. Lay Hands is given by the entry of stage 50 of the quest itself, and it works by touch.

**What the game data says** (`Knights.esp`):
- Quest `01002D3B` stage 50: `Player.Addspell ND06LayHands`
- Script `01000D61` of the spell: `if ( Self == NDKellenRef )` â€¦ `SetStage ND06 60`

So who it is for and what it sets both stand in the data.

**Fix:** read gifts from the quest's stages too, and the person from the spell's own script. `cast` then goes to that person, faces them and casts.
