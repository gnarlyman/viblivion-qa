**Harness issue (AI play).** `batch1_knight_136`, 2026-12-30, t964 to t1967.

## What happened
Urzara was to `gather` the plants beside Camp Ales in the Gold Coast. The action took the map back to Chorrol and walked up the mountain north-west of it, past two brown bears, towards the ground where Mandrake grows. The Mandrake Root had been asked for by name in the room of a shop (t482, `ground_outside`), bought there and eaten since.

## Cause
`gather` keeps the ground it is on the way to (`session.gather_ground`). `_still_ahead` drops it when another plant is asked for by name, but not when no plant is named.

## Plan
A ground belongs to the request that found it. Another request, also one without a name, starts anew from where the player stands.

## Fixed in #251
A kept ground is dropped when something else is asked for.
