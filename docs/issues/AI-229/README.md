# AI-229 · Report progress along a detour on long walks

_Formerly H-423._

**Harness / QA Runner, build 135.** Decisions 162–165 in `L5_terra_130` took [the long way](outward.png) toward the Arch Tower entrance `000272C2`. The model saw timeouts and reported an oscillation. It switched destinations after [passing the north gate](north.png). The pathgrid shows continued progress. It took another four walking decisions to return to the Great Hall via `0000090E`.

Path previews now measure the first leg using all waypoints and the final approach. The model still receives only five sample points. On a timeout with a single uninterrupted path to a fixed destination, `route_progress` compares the planned length with the walk still ahead on that path. Keep direct distance separately. A refreshed route can start from a different nearby node. No new movement, waypoint, marker or forced retry is introduced.

| Decision | Target | Path at start | Path remaining | Reported direct distance |
| --- | --- | ---: | ---: | ---: |
| 162 | Arch Tower | 18,018 | 14,805 | 2,999 |
| 163 | Arch Tower | 15,056 | 11,522 | 4,088 |
| 164 | Arch Tower | 11,579 | 8,291 | 2,841 |
| 165 | Arch Tower | 8,291 | 4,976 | 4,055 |
| 170 | Great Hall | 13,165 | 9,961 | 5,385 |
| 171 | Great Hall | 9,961 | 6,734 | 5,385 |
| 174 | Great Hall | 6,734 | 3,449 | 3,071 |
| 175 | Great Hall | Arrived | — | 124 |

Offline replay used the original observations and checked each of the 391 generated turn files for exact equality. All matched. The original synthetic detour controls failed for both live and mapped targets. Tests also cover an absent grid and duplicate exit names with distinct destinations. The measurements establish shorter paths. No claim about a future driver's decision or tower access.
