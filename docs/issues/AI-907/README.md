# {ID}: She searches Arpenia with Oreyn and never comes to the spot where he speaks

**Class:** AI Play Issue (harness). Not a game issue.

## What happened (Elara, "Azani Blackheart", stage 35)
- `batch1_good_108` t132 to t298 and `batch1_good_109`: three trips into Arpenia with Modryn Oreyn, about 20 minutes. He only says "Let's look around."
- She stood on `ArpeniaInteriorMarkerREF` (`00165BFF`), which the harness gave as the spot where the quest goes on. Nothing happens there.
- Nearest to `ArpeniaMarkerREF` (`0002C606`, [2141, 1537, -320]): 690 units. The script asks for 512.

## Cause
`FGD05OreynScript` starts Oreyn's talk ("Nothing! I knew it!") when the player is within 512 units of `ArpeniaMarkerREF` **and** Oreyn runs the package `FGD05ModrynFollow`. `quest_spots._held` gives up on a spot as soon as somebody else has a part in it.

## Fix
- `quest_spots.company` reads spots that also need one other person: they follow her (the stages come from the package), or have to be near the same place or near her.
- The spot names them, and counts as visited only when they are within 1,000 units.
- In the game data that adds four: Arpenia with Oreyn, the Dragonfires with Martin (`MQ16`), the Bruma gate with Burd (`MQ10`), and the spot of Kiliban in "Baiting the Trap".

## Checks
- `tests/test_play_quest_spots.py`: the script of Arpenia, the council chamber, and two that must not count.
- Live check open: Elara, next trip to Arpenia.
