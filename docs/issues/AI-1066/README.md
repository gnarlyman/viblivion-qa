**Class:** AI play issue (swimming).

### What happened
`vanilla_new_evil_025` (Veyrala) fought in the flooded lower floor of Fort Nikel, went under water after a battlemage, and came up under a ledge. `surface` swam straight up into the rock twice, two walks got stuck there too, and the session ended as stalled at 12:16 UTC. The next session went on from the last save.

The open water was 45 units beside Veyrala. Nobody asked where the air is: "There is a ceiling above you ... go back the way you came."

### Fix
`play/nav/dive.py` has the map of the open water. It now also answers "where is the nearest air?" (`dive.to_air`). When `surface` meets a ceiling, it swims there. Without a map, or with no air in reach, it says so as before.

### Checked in the game
`lab_air3`, from the save `vanilla_new_evil_025_t16555`, brought under the same ledge: out and up in 170 frames.

### Still to see
The same in a live career.
