# H-507 — Weather differs after a console load

- QA Runner or Game candidate / Weather sync
- **Open** · attribution pending.
- [`s_g146_imus_quit`](../../../scenarios/scripts/s_g146_imus_quit.txt) f03271 · R#12102 vs V#12106/12109 · [evidence](../G-146/evidence/EVIDENCE.md)

Weather diverges after a console load on both the G-146 base and fix. Check whether weather pins are reapplied.

The shots agree before `load g146a`. With `--weather-sync`, Retail then shows clear sky and both game builds show rain. Compare with an unsynced run to isolate the source.
