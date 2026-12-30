# {ID}: Leaves a house by the balcony, and falls

**Class:** AI Play Issue (harness).

**Seen by the user:** Veyra at the second entrance of a house, "not reachable from the ground and has no stairs, even though there's another perfectly usable entrance" (Nanette Don's House, Passwall).

## Cause
The house has a door at the ground (`000120B1`) and one on a balcony (`000120B2`, 530 units above the nearest path). Routes compared only distances, so from upstairs the balcony was the nearer way out. She fell (33 health lost), ran round the house and went in again.

## Fix
Doors of a house with no path at their height, while another door of the same house is at the ground, are used only when there is no other way, inward and outward. The game data has 14 of them, for instance at Benirus Manor, Weynon Priory, the Cheydinhal Fighters Guild and five houses in Skingrad.

## Fixed in PR #175: a test for every door outside, not a list of balconies

The door graph held each land outside as one place, whatever the height. So a landing on a balcony was joined to the street, and the walk's last stretch outdoors was always taken as possible.

A door outside now has to stand on the land (within 250 units) or by a path at its height (within 500 units). 20 of 935 do not. They are left out of the ways between places. The walk refuses them without a step and names the door that can be reached. A door in the air stays where a house has no other way in.

- Recorded play, 3,658 sessions: 351 doors were gone in by. The ones the rule rejects were only gone in by from the balcony itself.
- Lab `labfringe_5` (build 406): out by the ground door 00012DD2; `go_to 000120B2` refused at once with "Use another door of the same place: 000120B1".

Limit: the shapes of buildings are not in this test, so stairs without a path are not seen.

## Seen again 2026-12-30: down from a balcony by hand (`batch1_good_176`, turns 4900 to 5038, incident 175)
Elara left the Museum of Oddities by the upper door and stood on its balcony in Crucible. `go_to 00012CA1`, the street door 565 units below, was offered as "17 m away" and ran 17 s and 30 s into `timeout`, with two looks at the ground of 6.7 s each. Going back in by the door she came by worked at once. The offer of a door at hand should ask the same route planner as `travel`: from this balcony only the way back leads there.
