**Class:** AI play issue (path search indoors). Not a game bug.

### What happened
`batch1_knight_190` (Urzara), last mission of the Knights of the Nine, Garlas Malatar, Ceysel (`010016F8`). The barrier only falls when the orb `010016FE` ("Destroy Orb") on its platform is used. Three walks ended `stuck` against the foot of the platform, others `no_safe_route`, and then every try was refused as "Unreachable this session". The planner gave up on the ruin.

### Cause
The orb hangs 134 above the platform. `NavGrid._search` accepted a floor at most 130 (`GOAL_HANGS`) below its goal. With no floor for the goal there was no way, and indoors that means: walk straight at it.

### How common
In the game data, things indoors that had no floor by the old limit and have one within reach: 113 levers, chimes, altars and other things to use, 194 chests, 680 books, 1,266 other items, 546 doors (by their pivot; walks to doors mostly use the spot before the door instead). Examples: the Altar of Arden-Sul, the chimes of Brellach and Pinnacle Rock, a push button in Vitharn Keep.

### Fix
One value for what a character reaches from the floor, `ARM_UP` = 270 (eyes 120 up, an arm of 150). `levers.py` used it already. The path search takes the highest floor in reach below the thing. `GOAL_HANGS` is gone.

Checked on the real map from the six places where Urzara stood or got stuck: all lead up the stairs in the south or along the upper walkway to the platform.

### Still to see
Urzara using the orb in the live career.

### Seen live, 2026-12-31
`batch1_knight_191` (Urzara), first session with #354, in the same running game. From the entrance of Ceysel they ran past five Aurorans, reached the orb `010016FE` ("arrived", 88 away) and used it at 10:55:42 UTC (decisions 36–39). In session 190 every walk there had failed.
