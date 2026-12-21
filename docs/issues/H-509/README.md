# H-509 · `ess_diff` cannot read REFR records with the 0x800 (Havok moved) change flag

**Harness / QA Comparator (`ess_diff.py`)** · Open · found 2026-12-20 by the save scan

- REFR change records with flag `0x800` ("had a Havok move") carry an extra Havok block. The parser doesn't skip it,
  so the rest of the record is unreadable.
- A scratch fix in the scan's copy made about 400 more REFR records per save readable. A copy of the scan scripts is in [`savescan/`](savescan/) (`scan.py` has the workaround). The repo parser still lacks it.
- Related gaps: about 53 ACHR and 170-210 ACRE records per save are still unreadable ([H-504](../H-504/README.md)), and arrow and
  spell projectile records aren't decoded.
