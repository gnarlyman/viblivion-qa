# A worn quiver keeps a career from starting

**Class:** Harness / QA issue (AI play). Caused by #600 (AI-1293).

## What happened
`batch1_knight_242`, `_243` and `_244` ended at once: `ValueError: --from-node batch1_knight_241_t29846: max() iterable argument is empty`. The career halted on 2027-01-02, 07:01 MST.

## Cause
`probe_saves.spare_health` leaves the worn entries out and takes the best of the others. Since #600 it knows that an entry can stand for many pieces. When all pieces are in the one worn entry (arrows on the back), no other entry is left, and it took the best of nothing.

## How often
202 of 2,400 saves (the last three of each session) hold such an item. #600 was checked with armor only.

## Fix
The other pieces of such an entry are as the worn one. All 2,400 saves are read without an error.

Merged as #601 (`e01b3dee`) on 2027-01-02. The career starts again with it.

## Seen live, 2027-01-02
`batch1_knight_245` started with #601 from `batch1_knight_241_t29846`, the node on which 242-244 had failed.
