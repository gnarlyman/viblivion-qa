**Class:** AI Play Issue (harness). Not a game fault: the gates do what their scripts say.

## Seen
`batch1_knight_220`/`221` (Urzara, Tournament of Ten Bloods, Realm of Boethia; raw incidents 602, 603, 605, 609). Eight of the nine Chosen are dead. The last one (`00025644`) and Urzara stand on either side of War Gate `0003AC38`. Walks and attacks press against its bars, `travel` says "no_route" or "lies in the lava", the session ends as "stalled", the next one starts in the same place.

## Facts from the game data
Each War Gate opens by its trigger plate only when `DABoethia.warriorVAR` has its number (1 to 9, one more for each dead Chosen). `0003AC38` wants 11: it opens after all nine are dead. So the only way to the last opponent is back round the ring through the nine open gates, about 50,000 units.

## Causes
1. **Gate leaves at an angle were mirrored.** `levers._span` turned the leaf with the inverse rotation. Every gate that does not stand along an axis was put in the wrong place (also in AI-1171/AI-1192 checks).
2. Whoever stood *in* an open gateway had no starting point for the gate check: all its path points belonged to that gate. No gate further on was seen.
3. The way round a shut gate was not known outdoors: a plane has one path net, and the short way through the bars always won.
4. `go_to` to a gate sunk below the floor tested the gate's own position ("in the lava") before it took the spot in front of it.
5. Stepping on a plate counted as opening the gate, also when it did not move.

## Change
- The leaf turns with its gate. The live middle from the model equals the record (-219.64, -5306.29, 604.77 against -219.6, -5306.3, 604.8).
- Whether a swinging gate stands open is read from the game: its live middle against its middle at rest.
- In a gateway that is open, its points count as floor.
- `levers.way_round`: in a plane the path leads round a gate that is shut on the short way, however long that is.
- A plate that moves nothing ends as `shut_gate`, with the reason.

## Check
Recorded arena: 50,164 units with no crossing of a shut gate, found in 0.02 s. All 1,650 recorded chapters: open/shut of the War Gates read right each time.

## Open
- Fighting on behind bars: "hostile_near" ends walks for a foe that cannot reach her, and "attack" is offered on it again and again.
- After the eighth opponent the planner forgot the tournament and looked for portals.

## 2027-01-01: seen live (#495)
`batch1_knight_223`, first session on the new code, from the same trapped save: `travel` to the last opponent (turn 10) ran the whole ring through the nine open gates in one walk; `00025644` killed at turn 11; the last gate opened; out through portal `000A381A` at turn 20; quest finished with Goldbrand at turn 28.

Still open:
- The quest was put off ("160 decisions, it did not move, come back in 17 hours", `play/revisits.py:worn`) while the character could not leave its realm. The exception there holds only for the Deadlands (`_behind_gate`); it should hold for every place whose way out the quest itself opens.
- A foe behind bars that cannot reach her still ends walks with "hostile_near".
- The note on a War Gate says "opens for whoever comes from the far side"; in truth a count of the dead opens it.
