# Automatic looting leaves quest items from active plugins on their carriers

**AI Play / Harness**. Build 406, `batch1_good_128`, Repairing the Orrery. Raw incidents #58 and #59 share one cause.

| Incident | Bandit Carrier reference | Menu turn | Item | Free capacity |
| --- | --- | --- | --- | --- |
| #58 | `09129C3E` | 3764 | Dwarven Cog | 58.9 |
| #59 | `09129C41` | 5657 | Dwarven Coherer | 31.1 |

The references are actors. Both recorded Misc rows have zero weight and value. Replaying the visible rows from chapter 000001 with the recorded possessions returned `None` for both in `loot.wanted(..., body=True)`. Both item types have the quest flag in DLCOrrery.esp.

The session takes its quest names and protected forms from master-only commerce scans. Quest requirements and quest locations also read only the master. Use the active load order for all four, preserving the exclusion of ambiguous ordinary names and translating plugin references into runtime slots.

Verify both recorded rows return `quest` and that disabling the plugin removes its records.
