**AI Play Issue** (`play/quest_things`). `batch1_knight_192`, "Revenge Served Cold", turns 263 to 271.

Urzara killed the Goblin Netherboss, who has the Jade Amulet the quest waits for. The body was offered as "Search the body of Goblin Netherboss" like any other. The quest's name led on to where the boss had stood, a loot there searched a shaman, and the plan became "Leave the stalled mine search". The amulet was taken only because the way out led past the body (`took_on_the_way`), and the quest was completed.

**Cause.** The boss is drawn by level from a list of three goblins. Only chests and firmly placed people were known to hold a quest's thing, and nothing linked a body near her to it.

**Fix.** A list whose creatures all have the thing counts as its holder (in the game data: Jade Amulet, Rumare Slaughterfish Scales, Imp Gall). A dead carrier near her, known by its kind, is the first answer to where the quest goes on, and its body is offered with the reason.
