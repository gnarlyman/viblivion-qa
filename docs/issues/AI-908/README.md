# {ID}: She fast travels ahead of the one who leads her, and the quest cannot be finished

**Class:** AI Play Issue (harness). Not a game issue: the quest is written this way.

## What happened (`batch1_good_110`, Elara, "Azani Blackheart")
- t11: Oreyn: "There's one northeast of here, Atatar. My bet is that he moved his base there. I'll lead." The quest goes to stage 40.
- t20: fast travel to Atatar without him. t116: Azani is dead, stage 50. t119: she has Blackheart's Ring (`0002C633`).
- t155 and t171: Oreyn is still in Arpenia. He says "Azani Blackheart is dead, and our brothers avenged", and there is no topic for the ring.

## What the game does (from the data)
- At stage 40 Oreyn has the package `FGD05ModrynEscort` (`0002C60C`, type escort): he walks to Atatar and takes the player along. In Atatar he follows (`FGD05ModrynAtatarFollow`).
- The topic `BlackheartsRing`, which ends the quest (stage 100), is opened by one line only, `0002C58B`. That line needs Oreyn **in the cell Atatar** at stage 50.
- At stage 50 none of his packages takes him to Atatar. So the quest stays at stage 50, and with it the line of the Fighters Guild that comes after.

## Wanted
While somebody escorts her for a quest (a package of type escort with the player as its target, at the stage where the quest stands), she follows them, and does not take the map to where they lead. Related: AI-895.

## Fixed (PR #172)

`guides.py` reads from the game data who leads the player at which stage of a quest, and `onward` follows them before repairs, loot and planning. Game lab on build 406, from the save right after Oreyn's talk: they followed Oreyn through Arpenia, out of the door and overland to the door of Atatar without losing health.

Elara's own quest does not come back with it: Azani Blackheart is dead (stage 50), Oreyn stayed behind in Arpenia, and none of his packages brings him to Atatar any more. As far as the game data says, the ring talk cannot open for this character.
