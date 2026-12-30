**Class:** AI Play Issue (missing ability). `vanilla_new_evil_006` (Veyrala), build 408, Brina Cross Inn, incident 166.

## What happened
For the Mages Guild in Anvil, Arielle Jurard says "Don't speak to me further until you've rented a room." The innkeeper Christophe Marane (`0002DC05`) offers "Bed". `ask` left services out, listed them, and told the planner to "activate them and choose it", which no action does. The planner's own instructions said to "take the topic Bed". Veyrala asked him five times and came back to the inn again and again.

## Fix
`ask` takes a `topic`: exactly that line of their list, also a service. The question that follows ("Yes" or "No") is answered like any other. The result of an `ask` at an innkeeper says how to rent the bed.
