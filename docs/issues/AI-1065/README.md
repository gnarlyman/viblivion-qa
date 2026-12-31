**Class:** AI play issue (shops).

### What happened
`batch1_neutral_194` (Veyra) stood in Rowley Eardwulf's shop to furnish Deepscorn Hollow. The plan said "Deepscorn Bedroom". The ware is called "Deepscorn Bedroom Area". `buy` answered "Nothing here has that name. Did you mean Deepscorn Bedroom Area?" five times in seven seconds, and the session ended as stalled. The next session did the same with "Deepscorn Hollow, Bedroom Area".

### Fix
If exactly one ware nearly has the name, and nothing in the whole game is called exactly what was asked for, that ware is meant and bought. "Steel Bow" never becomes "Fine Steel Bow", since a Steel Bow exists. With two such wares the shop asks back as before.

### Still to see
The furniture bought in a live career.
