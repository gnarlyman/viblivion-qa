# ~~GH-#30 (`P3`): Strange Candle Doesn't Open Hidden Door (`[switch]`~~

| Field | Value |
|---|---|
| **ID** | `GH-#30` |
| **Domain** | ~~Non-Issue (Out-of-Date Save)~~ |
| **Category / Title** | Vanilla Save Script Var Retention (Already Fixed `72e844b`) |
| **Status** | **NON-ISSUE / OUT-OF-DATE SAVE 70 (`CLOSED` upstream)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`Save 70` carries baked pre-`72e844b` script vars (`init=1, target=0`) failing identically on Retail `1.2.0416` (`R#s70`); fresh saves on `origin/main` (`f3128e1`) open the Skingrad secret door cleanly

## Evidence & References

Live Retail `s70` + `main` verification (`lane4_evidence`), Plate `10`

## Detailed Notes (Section B3 — Upstream GitHub Issues Triage & Resolution (`#8`, `#30`, `#32`, `#36`, `#37`, `#38` + Non-Bugs `#7`, `#17`, `#29`, `#31`, `#39`))

- ~~**GH-#30 (`P3`): Strange Candle Doesn't Open Hidden Door (`[switch]` — Skingrad Rosethorn Hall Secret Door)**~~ — **NON-ISSUE / OUT-OF-DATE SAVE (`Save 70` — Already Fixed on `origin/main` by `72e844b`, `CLOSED` upstream `COMPLETED`)**. Verified side-by-side in `lane4_evidence`: `Save 70` carries baked pre-`72e844b` script ref variables (`init=1, target=0`) failing identically even on Retail `1.2.0416` (`issue30_retail_s70_f270.png`), whereas fresh saves on `origin/main` (`f3128e1`) open the secret door cleanly (`issue30_fresh_vib_after.png`, [10_github_gamepad_ui_fixes.png](<artifacts_root>/artifacts/resolution_evidence/10_github_gamepad_ui_fixes.png)). *Not a current `main` engine bug.*
