## What happens
A plan may name a thing by its reference (`survey 01001442`). When that reference is not a person or a chest, the search found nothing and showed the list of exits instead. `onward` then took the first exit for the thing and walked the character out of the building.

Seen in `batch1_good_202`, decisions 3-5 and 14-16, and `batch1_good_201`, 95-96: Elara was led out of Fort Bulwark twice while looking for a thing inside it.

## Cause (harness / AI play, no game fault)
- `world.search` knew references of people and chests only, not of other placed things.
- `onward` did not tell "here is the thing" from "I do not know it, here are the exits".

## Fix
- `world.search`: any placed thing is found by its reference.
- `onward`: exits shown for an unknown reference are never taken as the thing.
- Tests: `test_any_placed_thing_is_found_by_its_reference`, `test_the_ways_out_are_not_the_thing_that_nobody_knows`.
