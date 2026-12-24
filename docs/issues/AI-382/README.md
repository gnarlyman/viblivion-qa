# AI-382: gates that a lever opens, and enemies who have not noticed her

**Status: BUILT on 2026-12-24, checked on recordings and the master file. Not seen live yet.**

## 1. A gate with a lever

- **Seen:** `life_01_009`, Fort Blueblood. She walked into an iron gate, tried the gate ("opened remotely"), its lever behind the
  bars, a step aside and a way back to the path, and then found the way round: eight decisions.
- **Cause:** nothing told her which lever opens which gate, or on which side of the gate it hangs. The game data has it all:
  - A switch activates its parent (`XESP`).
  - The script of a gate says that it opens a path (`enableLinkedPathPoints`).
  - The path grid names the points that are closed until then (`PGRL`).
- **Now (`play/levers.py`):** 304 gates in the master file, 187 of them with a switch.
  - A walk that gets stuck at a shut gate goes to the lever, when that is on her side, uses it and walks on, in the same decision.
  - When the lever is on the other side the walk ends as `shut_gate` and names the lever and its side.
  - A lever in the nearby list says which gate it opens.
- **Checked:** the recorded position in Fort Blueblood names lever `0003C32B`, "on the other side", which is right.

## 2. Enemies who stand there and have not noticed her

- **Seen:** `life_01_009`, Telepe. The place was "not cleared", nobody hostile showed, and she searched the halls for them.
- **My first explanation was wrong:** I took them to be behind the gate. That gate only closes off a hall with coffers. They
  stood in the open south hall. The shim calls an actor hostile only once it has noticed her, so she was never told of them.
- **Now (`play/foes.py`):** the master file gives the aggression of everybody: 100 for people from a spawn list, 5 or 6 for
  townspeople and guards. Whoever has 50 or more counts as an enemy before the first blow.
  - The nearby list shows them up to 4,000 units away with `"enemy": "has not noticed you"`.
  - The note on an uncleared place names the nearest one alive, and how far it is.

Open: live evidence for both.
