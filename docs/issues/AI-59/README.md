# AI-59 · Remote search ignored the walk beyond the first door

_Formerly H-249._

**Harness / QA Runner. Fixed in offline replay of build 135 observations.**

In `MG_brew_01`, Terra searched for Lady's Mantle at turns 3 and 16. From the guild and then the city, the first placement was at (-156721, 28817, 8812). Search measured distance to the first door and treated the rest of the journey as a tie. Earlier records won regardless of distance across the province. At turn 114 the same search from outside the city found a much closer plant near (96770, 88919, 7193). The live driver corrected course on its own.

[Static search](../../../src/vibqa/play/world.py) keeps minimum directed door depth, then estimates the walk from the player to the first door, from each landing to the next departure and from the final landing to each match. One best approach per outgoing door keeps the search bounded. Positions are only compared within a shared coordinate space. Results are estimates. An actor's placement does not prove current presence, and a plant's placement does not prove a harvest.

## Verification

Replayed all three observed positions against the same master and search text. All now rank `0006F4D1` first, via the guild exit `00035F49` from inside, via city door `00007A6A` from Cheydinhal, and directly from outside. These checks concern ordering only. The running process retained the old code.

[The regression test](../../../tests/test_play_world.py) uses two loading doors and two different city gates. Before the change, a far placement with the lowest ID displaced a near result. After the change each plant is ranked by estimated walking distance and suggested via the appropriate gate.
