# To and fro through the same doors of an Oblivion gate: 190 decisions and still inside

**AI Play / harness** · `batch1_knight_075`, the gate outside Anvil, build 398, 2026-12-28. No game bug.

**Seen**
- Urzara wants out of the gate to repair broken gear. In 15 minutes (turns 0 to 190) they went back and forth through the same pairs of doors, for one destination after another: Cheydinhal, Oblivion Gate, Anvil, Norbert Lelles, Varel Morvayn.
- The planner saw the loops and named the doors to avoid. Each new search led back to one of them.

**The land** (doors taken in sessions `_070` to `_075`)

| Piece of the Wastes | Doors |
| --- | --- |
| A, with the gate `0009BDE9` | Worm Gut Channels |
| B | Nether Tunnels to The Scratch Paths; Oblivion Cave to The Red Gnash Channels |
| C | The Red Gnash Channels; The Flesh Spire |

The Scratch Paths join B to the lower floor of Molten Halls. The upper floor of Molten Halls leads to Worm Gut Channels and the gate. They had come down from the upper floor by a drop of about 300 units.

**Causes**
1. **Inside a cave the search takes the Wastes for one piece.** Outside, the route by floors names the right doors (`0009BDDD`, `0009BE98`, `0009BDDE`). In the cave a new search takes the nearest door to the Wastes, which is the one they came in by.
2. **Doors drawn by lot are always taken for unknown.** Each of the five led to the same place every time, one pair 16 times each way. The search still hopes that the next time it leads to the gate.
3. **So nobody says that no way back is known.** Taking the Sigil Stone closes the gate and brings them out.

Evidence: `E:\ViblivionQA\ai_sessions\batch1_knight_075\events.jsonl`. Related: AI-568, AI-653.

**Fixed in PR #129** (2026-12-28)
- The game links a drawn door to its other end once and for good (`TESObjectDOOR::LinkRandomTeleportDoors`). The harness now remembers both ends, also in the save.
- From a cave the way home leads to the plane's own gate. When no way back is known, the search says so and names the Sigil Stone.
- Checked on 90 recorded passages and 1,471 pairs of places without a false alarm, and live from the save `batch1_knight_075_t07328` (`lab_ai864_a`): the loop ends after two doors.
- For Urzara there is in fact no way back known: a 300-unit fall in the Worm Gut Channels (`batch1_knight_070`, turn 6038) cut it off.

**Second part in PR #131** (2026-12-28). In `batch1_knight_077` the loop was gone, but the goals still asked for a smith in Anvil. When no way back is known, the Sigil Stone is now the first goal and errands wait.

**Live, 2026-12-28:** `batch1_knight_078` went from the Wastes to the Dead Halls of the tower in 13 decisions, straight for the Sigil Stone, with no door taken twice.

## Confirmed to the end
`batch1_knight_078` took the Sigil Stone at decision 67, about eleven minutes after its start, and closed Anvil's gate.
