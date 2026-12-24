# AI-374: she fought an enemy through a shut door

**Status: FIXED, live check passed (`door_fix_01` to `04`).**

- **Seen by the user** in `shara_kv_set2`, steps 2345 to 2663: 24 seconds of swinging at a shut door, with a Clannfear
  behind it. The game opened it in the end, not her. It is a swing door, not a transition door.
- **Cause:** the fight code never looked at doors. It aims at the enemy and walks up to it.
- **Fix, for any swing door and any enemy, from game data:**
  - A shut door that stands across the line to the enemy, near enough to open, with no sight past it, ends the exchange
    (`skills.shut_door_between`, from where the door is drawn).
  - The door is opened and the fight goes on (`chores.around`). A locked door, or one that is a crime to open, goes back
    to the player as a choice. A transition door never counts.
  - When any shut door opens, whoever opened it, "no way between you" is worked out afresh (`reach.observe`).
- **Checked:** over 25,115 recorded fight steps the rule applies once, here. Live from the save before that door: the door
  was opened at once and the enemy killed in 4 of 4. The first version failed 3 of 3 (`door_live_04` to `06`): an
  idle enemy has no sight reading, and "no way" outlived the shut door.
