**Harness issue (AI play).** `batch1_knight_134`, 2026-12-30, incident 73.

The quest "Miscarcand" is named after its ruin. The guide says: travel with query "Miscarcand", which goes to the Great Welkynd Stone in Morimath, the deepest part. In the entrance hall, also called Miscarcand, the pilot ticked that step off as "already there", again and again, and each time a new plan was needed. The planner got on by naming the next hall.

**Cause:** `pilot._is_there` compares the query with the name of the room and does not know that the query is the title of an open quest.

**Plan:** the title of an open quest means the place where that quest goes on, as long as the harness knows one. Only without one is it a place name.

## Fixed in #252
The title of an open quest with a known next spot means that spot.
