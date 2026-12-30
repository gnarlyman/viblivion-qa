# Automatic looting leaves quest items from active plugins on their carriers

**AI Play / Harness**. Build 406, `batch1_good_128`, Repairing the Orrery. Raw incidents #58 and #59 share one cause.

| Incident | Bandit Carrier reference | Menu turn | Item | Free capacity |
| --- | --- | --- | --- | --- |
| #58 | `09129C3E` | 3764 | Dwarven Cog | 58.9 |
| #59 | `09129C41` | 5657 | Dwarven Coherer | 31.1 |

The references are actors. Both recorded Misc rows have zero weight and value. Replaying the visible rows from chapter 000001 with the recorded possessions returned `None` for both in `loot.wanted(..., body=True)`. Both item types have the quest flag in DLCOrrery.esp.

The session takes its quest names and protected forms from master-only commerce scans. Quest requirements and quest locations also read only the master. Use the active load order for all four, preserving the exclusion of ambiguous ordinary names and translating plugin references into runtime slots.

Verify both recorded rows return `quest` and that disabling the plugin removes its records.

## Resolved in [#232](https://github.com/gnarlyman/viblivion-qa/pull/232) (`f568b347`)

~~The Bandit Carriers' zero-value quest items are left behind.~~ The session now reads active plugin quest flags, scripts, item locations, carriers and quest targets using the same TES4 load order. The script reader associates all five required parts with their separate pickup flags. Collecting one keeps the others on the list.

Replayed the original menu tiles and recorded possessions on main with load order `917afa6b9c0c89d624ebd913`. Both decisions changed from `None` to `quest`.

- [Cog frame](http://127.0.0.1:8770/api/ai/sessions/batch1_good_128/frames/t1249.webp) near turn 3764. Carrier `09129C3E`, item `0911BEE8`.
- [Coherer frame](http://127.0.0.1:8770/api/ai/sessions/batch1_good_128/frames/t1765.webp) near turn 5657. Carrier `09129C41`, item `0911BEE5`.

Frame links use the QA host. The Coherer is partly obscured by the potion count prompt in the saved frame. The decision replay used the unobstructed menu row. Master-only requirements, spots, aims, gate ends, protected forms and loot names matched the prior results. 475 focused tests passed, Ruff clean, replay 32/32 plus 4/4 controls. The active cache was rebuilt and reloaded in 17 ms. No career was restarted. Live pickup remains unobserved.

Seen live in `batch1_good_132`: turn 1201 took the Dwarven Coherer (`09129C41`), turn 2614 the Dwarven Cog (`09129C3E`), both from carriers that had counted as searched.
