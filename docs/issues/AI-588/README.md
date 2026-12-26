# AI-588: She ran into the great gates round an Oblivion keep

**AI Play** · fixed, seen in the game (`rt_shara_14`) · seen in `rt_shara_13`

Behind the Chorrol gate four great gates cut the ring round the keep into four yards. Nothing opens one on the spot ("This gate is opened elsewhere"). She got stuck at three of them, stood before a gate control in a tower, and left without using it.

**How the game does it:** the control at the top of a tower sets `GatesOpen`. A trigger zone at that tower's ground door then opens the gate, and any gate linked to it. The game data has two of the names swapped: "Tsunami Gate Control" is in the Tornado tower and opens the "Tordando" gate.

**Fix**

- `levers._walls` reads gates, controls and links from `Oblivion.esm`.
- Routes do not pass a shut gate or its walls, which reach as far as the bridge above it (1,300 units to each side).
- The control can be a step of a route, like a door: she goes to it, uses it and looks for the way again.
- A control she was sent to is used on arrival, unless what it opens stands open.
- A gate opened once stays open, and the walking paths on both sides are joined in the gateway. The game's own paths end before and behind it: right after opening the gate she walked straight at the next door and off a ledge.

**Seen:** in `rt_shara_14` she used the control at 31 s, went through the gate and was in the next tower at 163 s and in the keep at 213 s. The path through the gateway came after that run.

**Checked against the data:** there is a way from the gate to the Sigil Stone in every plane that has one, except for the two below.

| Plane | Gate | Why |
|---|---|---|
| `2C4F8` | `00031BC9` | Its great gates open by a trigger zone without a control |
| `2C5E4` | `00091CA2` | Long bridges that are "opened elsewhere" |

Tests: `tests/test_play_great_gates.py`.
