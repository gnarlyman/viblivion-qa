# H-513: save comparison fails on builds with upstream #144

**Status:** OPEN. The game change is intended.

Builds with [new-coke/viblivion#144](https://github.com/new-coke/viblivion/pull/144) (`120607fc`) no longer save an empty head-target entry (extra data type 79) for actors that have no target. Retail and `main` do. The comparator reports each one as `extra_data_mismatch` and fails the save gate.

| Vanilla `s_probe47_port_van` | Save size | Save match | Gate |
|---|---|---|---|
| Retail `R#13966` | 974,897 | | |
| Build 357 `V#13986` | 974,903 | 99.82% | pass |
| Build 360 `V#13976` | 962,663 | 88.24% | `STATE/SYSTEM FAILURE` |

- 2,444 references lose one 5-byte entry (12,220 of the 12,234 bytes). No other extra data type is missing.
- `ExtraDataList::SetHeadTrackTargetExtra(0)` used to add an entry with a null target. It now adds nothing.

## Next

Ignore type 79 entries with form 0 in `ess_diff.py`, on both sides.
