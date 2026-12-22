# H-59: QA Comparator / Retail Oracle — Retail "Pitch" Was `Angle.y`: Every Scripted Look Up/Down Failed the Pitch Check

| Field | Value |
|---|---|
| **ID** | `H-59` |
| **Domain** | Harness / QA Comparator and Retail Oracle |
| **Category / Title** | QA Comparator / Retail Oracle — Retail "Pitch" Was `Angle.y`: Every Scripted Look Up/Down Failed the Pitch Check |
| **Status** | **COMPARATOR FIXED IN `viblivion-qa` (`harness/next-fixes-3`, `999888a`); stand-in `f20` logging still open** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Found by worker w10 (shared ~16-point state loss), checked by the lead in code. The Retail stand-in logs the dwords at player `+0x24..+0x34` (`tools/retail_standins/d3d9.cpp:263`: `+0x2C/0x30/0x34` = position, `+0x28` = yaw), so rotation is `+0x20/+0x24/+0x28` and pitch (`Angle.x`, `+0x20`) was never logged; `state_diff.py:146` read `f24` (`Angle.y`) as pitch. Retail "pitch" is therefore ~0 in every golden, and a viblivion run that looks down (e.g. `s_items_use` 89°) failed the check although the end saves agree (worker: `Angle.x` 82.24° on both engines in `s_items_use`, 77.31° in `s_crafting_spellmaking_enchant_sigil`). Fix: Retail samples without an `f20` field have no pitch, and pitch is scored only when both tracks carry it (`orchestrator.py`, `state_diff.py`); tests `tests/test_state_edge_and_pitch.py` fail without it. **Open:** log `f20` in the stand-in so pitch can be compared again; that changes the stand-in sha and so every golden's capture fingerprint (full recapture), so it waits for a planned recapture.
