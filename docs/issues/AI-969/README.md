# Floor plates that must be trodden in order are never solved

**AI Play Issue.** Fort Bulwark (`01000FD6`), gate `01000FD9`, `batch1_knight_149`, incident 105.

- Plates 1-2-3-4 must be trodden in order. Eight other plates set the count back to zero when somebody comes within 32 units.
- `levers.py` knew the order, but walked each leg along the path grid. From plate 2 to plate 3 that path passes 22 units from reset plate `010010D3`, so the count was lost on every try (turns 157, 416, `knight_148` turn 2611).
- Fix: between plates the walk is straight when that line stays clear of all reset plates. After a reset the sequence starts over once.
- Lab `lab_ill_plates2` (build 407, from `batch1_knight_149_t00422`): "the plate in the floor opened Gate", arrived at the door behind it.
