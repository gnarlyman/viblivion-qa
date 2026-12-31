**Class:** AI play issue (rule on breaking the law for a quest). Not a game bug.

### What happened
`batch1_good_191` and `192` (Elara, chaotic good), quest "Unfriendly Competition". Agarmir's front door `0001CE2F` has an Average lock while he is out. The quest needs the Macabre Manifest from his basement. Elara stood before the door at noon, had ten lockpicks, and was told "To pick this lock is a crime. Look for its key, or for another way." They walked to the same door again and again; session 191 ended as stalled there.

`vanilla_new_evil_024` (Veyrala, chaotic evil) picked the lock and has the manifest: whoever steals for gain needs no quest as a reason.

### Cause
`alignment._behind` asked whether the quest goes on in the room **directly** behind the door (`0002C1AA`, the house). It goes on in `0001CEE3`, the basement, one room further. So every good, neutral-lawful or lawful character is kept from a house when the quest is in its cellar or upper floor.

### Fix
`World.leads_into(door, room)`: whether the door is on the way into that room, through as few rooms as there are. A house over the sewers does not count as the way to everything in them. The break-in rule uses it. Who may steal for which quest is unchanged.

### Still to see
Elara opening the door unseen, in the live career.
