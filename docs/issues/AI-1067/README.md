**Class:** AI play issue (searching containers). Raw incident #238.

### What happened
`vanilla_new_good_020` (Brienne) had all three keys for the Waterlogged Chest (`0003859D`, "A Brotherhood Betrayed"). The chest opened, and the quest moved on: "Opening the waterlogged chest with all three keys, I discovered the artifact to be an amulet." That news lies over the open list. `loot` took it for a refusal, closed the chest without a look into it, and noted it as shut for good. The Mundane Amulet is still in the chest.

By the game data, `MS11ChestScript` calls `Activate` and then `setstage MS11 115`, so the list and the news come together.

### Fix
`loot` clicks away what the game says first, and then looks whether the list is there. A chest that only says something counts as shut, as before.

### Still to see
Brienne goes back for the amulet.
