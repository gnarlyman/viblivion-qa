# AI-357 · Late shim frames leave turns without a frame and leak the BMP

**AI Play Issue** · Play harness (`src/vibqa/play/session.py`) · **OPEN**

## Impact

- `Session._frame_png` ([session.py:1665](../../../src/vibqa/play/session.py#L1665)) waits 20 × 10 ms for `mailbox/frame_<seq>.bmp`. When the shim writes it later, conversion fails, the turn's `frame` is empty, and the BMP is never deleted.
- In session `20261219_204752_c82b`, 96 of 6,163 turns have no frame, and the mailbox holds exactly 96 leftover BMPs. Each one is numbered one after a frameless turn's `seq` (turn 177 → `frame_000178`, 691 → `frame_000692`, …).
- Across `E:\ViblivionQA\ai_sessions`, 251 sessions (2026-12-19..21) held 12,998 leftover BMPs (11.2 GiB). The median was 11 per session. One older session, `20261218_085010_50fe`, held 8,913 BMPs (8.2 GiB) and had no `frames/` folder.
- Judges, the WebUI timeline and frame-based reviews lose those turns' images.

## Cleanup (2026-12-22)

The leftover BMPs were converted losslessly to `mailbox/frame_<seq>.png`, with pixels compared before each BMP was deleted. The missing frames are still recoverable from the mailbox.

## Proposed fix

- Wait for the BMP until its size is stable, with a longer cap (for example 2 s), instead of a fixed 200 ms.
- On the next turn, move any late `frame_<seq>.bmp` into `frames/` and attach it to the turn that is missing a frame.
- Delete or convert any remaining mailbox BMPs at session end.
- Regression test: a fake shim that writes the BMP after 300 ms must still produce a frame and leave no BMP.
