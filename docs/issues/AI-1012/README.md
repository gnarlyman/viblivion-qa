**Type:** AI Play Issue. Seen in `batch1_neutral_186` (Veyra), Fort Bulwark, main chest `01001D12` ("Wisdom of the Ages").

- Turn 0: `loot 01001D12` ended with "done", took nothing, and listed `left: ["Rodgar's Skull"]`. That is the thing the quest wants. Searches for "Rodgar's Skull" then found nothing (turns 4, 5, 8).
- Turns 1 and 33: `loot 01001D12` said `already_searched`, "It refills after three days". The game's script puts a new thing in after each one that was placed right.

Veyra got around it by opening the chest by hand. It cost about 10 turns, and the quest went on.

**Question for the fix:** who says that a thing in a chest belongs to an open quest, and that a script fills a chest again? `loot` should take the one and not refuse the other.
