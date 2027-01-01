**AI play issue.** `batch1_knight_215` (Urzara) in Lindai, turns 616-650, raw incident #509.

**What happened:** eleven walks in a row ended in "fell", at the same spot (-186, 1536), for 48 health each. Urzara called it a cliff. Before that, turns 622-624, "off this plate" cost 43 health three times.

**Cause:**
1. The spot is a floor that sinks into spikes and comes up again after seven seconds (`ARTrapSpikePit01`, trigger zone over it, armed again after 10 s). 12 of them are in the game. The path data has a node in its middle with no price, although there is open floor on both sides. The sinking was taken for a fall off a ledge.
2. `smashers._beside` looked for a point off *this* plate. In a row of three plates that point lay on the next one.

**Fix (same owner, `smashers.py`):**
- Sinking floors are plates too (`Smasher.sinks`): routes go round them where there is a way; carried down, one waits until the floor is up and goes on.
- Off a plate means off every plate in the row.

**Checked on the real map:** the route from the hall to the way out of Lindai now passes beside the pit; from all three plates the step leads to solid floor.

Urzara got out at turn 654 by another way.
