# {ID}: Leaves a house by the balcony, and falls

**Class:** AI Play Issue (harness).

**Seen by the user:** Veyra at the second entrance of a house, "not reachable from the ground and has no stairs, even though there's another perfectly usable entrance" (Nanette Don's House, Passwall).

## Cause
The house has a door at the ground (`000120B1`) and one on a balcony (`000120B2`, 530 units above the nearest path). Routes compared only distances, so from upstairs the balcony was the nearer way out. She fell (33 health lost), ran round the house and went in again.

## Fix
Doors of a house with no path at their height, while another door of the same house is at the ground, are used only when there is no other way, inward and outward. The game data has 14 of them, for instance at Benirus Manor, Weynon Priory, the Cheydinhal Fighters Guild and five houses in Skingrad.
