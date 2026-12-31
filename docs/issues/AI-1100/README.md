# A shut inner door on the way over the floor was never opened (Baenlin's House)

- **Domain:** Harness / AI play (walking), all characters
- **Seen:** `vanilla_new_evil_044`, quest "Accidents Happen", incidents #335 and #337: the Mounted Head Fastenings stood as "unreachable" behind the shut Crawlspace Door. Veyrala walked to and fro before it and gave the quest up.

## Cause
1. The way over the solid floor map leads through the door. When she stopped at the shut leaf, nothing opened it: only the path-data walk knew inner doors.
2. The world index left the door out. It is switched off at the start, has an editor name (`CrawlspaceDoor`) and leads to no other cell; only doors with a destination were kept. So no rule could tell that it just swings open. 20 such doors exist in the game.
3. After a door had opened, places in the room stayed marked as tried in vain.

## Fix
- `_GateWalk.opens`: on the floor way, the shut inner door right before her is opened, once a walk; not when locked, refused, or with an enemy near.
- `world`: a named door that swings open where it stands is known, also when it comes later. Doors that lead wherever the lot falls (gates to Oblivion) stay out.
- A door that opens clears the "tried in vain" marks of its cell.

## Check
`lab_head2` (node `vanilla_new_evil_044_t05544`): one `travel` opened `000174B1` and arrived at `0002D6DA` in 664 frames. Before (`lab_head1`): "stuck" twice, door shut.
