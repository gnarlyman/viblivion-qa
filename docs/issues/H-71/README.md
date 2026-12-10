# ~~H-71: QA Comparator — SPEL `SPIT` Tail Padding Not Masked in `created_forms` (`s_crafting_spellmaking_enchant_sigil`)~~

| Field | Value |
|---|---|
| **ID** | `H-71` |
| **Domain** | Harness / QA |
| **Category / Title** | QA Comparator — SPEL `SPIT` Tail Padding Not Masked in `created_forms` (`s_crafting_spellmaking_enchant_sigil`) |
| **Status** | ~~**FIXED in `22d4b9e`**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Worker w15: the created `ArcaneBlast` SPEL's 16-byte `SPIT` ends `00ff7f7f` in Retail (`R#2114`) and `00000000` in viblivion (`V#2882`, `V#2658`); same flags byte, only the 3 padding bytes differ (stack garbage on Retail), which `_mask_created_form_subrecord` masked for `ENIT` but not `SPIT`. Now masked; `R#2114` vs `V#2658` has no created-form failure. Still open from the same worker: `V#2882` alone has ENCH/WEAP IDs shifted by one (`0xFF000904/903` vs `903/902`; single run, unproven).
