# Locked in with the Great Welkynd Stone, 430 units from the plate that opens the way out

**Classification:** AI Play Issue / Routes, gates. Not a game issue. Seen on build 399.

## What was seen
Veyra (`batch1_neutral_094` and `_095`) had the Great Welkynd Stone and the Miscarcand Key, and could not get out of Morimath for well over 100 decisions. Veyra went to the two Very Hard gates (`00022906`, `00024E76`) again and again, and looked for switches in other ruins. The surveys said "shut off by the Hidden door, and no switch for it is known".

## The way out
The King of Miscarcand comes out through the wall `00022904`, which a script of the game opens. In his chamber a plate in the floor (-2432, 3008, -1600) opens three more walls (`00095E3A`, `00095E3B`, `00095E3C`), and the way out lies behind them (see AI-675). In `batch1_neutral_093` the King is seen walking out through `00022904` at decision 78.

## Cause
`levers.py` had two answers for a wall that a script works and whose state is not known. For "what bars the way?" it may stand open. For "which plates and switches can she get to?" it was shut. So the plate counted as out of reach, and as nothing else opens those walls, no way out was known.

## Fix
Both use the first answer now. If the wall is shut after all, the walk ends at it, it is noted as shut, and the plate is out of reach again.

**Checked** with the map data and the saved state of `batch1_neutral_095_t02674`: before, no plate in reach and the door to Miscarcand barred. After, the plate is in reach and the door is not barred. The route from the hall to the plate has four points.

Test: `tests/test_play_gates.py`.

## Confirmed live (2026-12-28)

`batch1_good_092` (Elara, build 399, code of PR #148) left Morimath with the Great Welkynd Stone:

- Decisions 23-24: on the way to the exits the walk led over the plate (step 2353, at -2380, 3002) and on into the passage behind it.
- Decision 31: the door to Miscarcand `000162FC`, opened with the Miscarcand Key.
- Decision 35: in Miscarcand, 374 health.

The King was dead by then (decision 14). `batch1_neutral_095`, on the code before the fix, stalled in the same hall after 143 decisions.

**Correction to the note above:** what the Miscarcand Key opened at decision 31 was the gate `000C58BA` (lock: Hard) on the way. The door to Miscarcand `000162FC` was reached at decision 34 and used at 35; it asked for no key.
