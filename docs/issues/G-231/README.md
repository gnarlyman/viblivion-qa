# The Gatekeeper's blow throws the player through the closed gate of The Fringe, out of the playable area

**Status of this page: candidate. Game or original behaviour is NOT decided yet.** Found by `@claude-lead`, seen by the user in the live view.

## Seen (`vanilla_new_knight_071`, Mograsha, build 415, 2027-01-02, about 09:41 MST)
- The player stands in the arch of the closed, locked "Dementia Entrance to Gates of Madness" (`00016FE5`, at -31782,-1595,1762). The Gatekeeper (`000435B7`) strikes: 179 -> 151 health.
- Turns 5287 to 5298: -31779,-1705 -> -31764,-1696 (then the inventory is open for a moment: a potion) -> -31702,-1656 within 5 frames (74 units) -> -31636,-1611. The plane of the gate lies between the third and the fourth place.
- From there on the player is behind the gate. Only distant scenery is there. Every walk ends stuck, every later save (t05475 to t06755) lies there too.
- 503 recorded steps of that session were tested against the collision shapes of all fixed objects there: none went through one. So it was the gate itself (a door) that did not hold.

## Same save, builds 407 and 424
Test games `lab_gkp1` (407) and `lab_gkp2` (424) started from node `vanilla_new_knight_071_t06755`, behind the gate. In both the player then walks out through the side walls of the gate building (-31820,-1465 -> -31927,-1264), stands inside hollow walls, and comes round its west end (-32254,-1823). On 407, 29 or more recorded steps cross fixed shapes. So from behind these walls do not hold either, and the build makes no difference.

## Not known
- Whether the original game does the same (the knockback is vanilla: `Actor.cpp`, `SetVelocityModifier`, at most 512 units a second).
- Whether the closing of the inventory in the middle of the throw has a part in it.

## To do
- `@agy-lead`: compare with the original: stand with the back to the closed gate and take the Gatekeeper's blows.
- AI play: a character behind a closed gate that leads to another place must notice it (see AI-1307).
