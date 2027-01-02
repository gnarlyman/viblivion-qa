# A gate whose wings swing toward her: pushes at the wing, shuts it, and opens it again

**Domain:** Harness / AI play (`play/skills.py`, `_GateWalk._in_line`). Not a game bug.

## Seen
The Iron Gate `0006EE29` in the grounds of the Arcane University, on the way to the Arch-Mage's Lobby (`00003884`).
`batch1_good_234` (steps 46-50), `vanilla_new_knight_056` (450) and `batch1_neutral_231` (454-455) got stuck there at the
same spot, 868 units from the door: 40 to 110 seconds each. They got in by another door in the end.

## Cause
The gate has two wings that swing toward the one who comes from the south-east, and sweep them aside. They then stand
beside an open wing, which is between them and the gap. `_in_line` (AI-842) knew only a gate that swung *away*. So the walk
pushed at the wing, shut it, opened it from the same spot, and was swept aside again.

## Fix
Beside a wing that swung toward her: first straight back past its free end, then before the middle of the gap, then
through. Between the two wings: before the middle, then through.

**2027-01-02:** merged as #584. Lab `lab_wing2` from the saved spot: through the gate in 468 frames (before: 2,186 and 2,562 frames and "stuck"). Not yet seen in a live career.
