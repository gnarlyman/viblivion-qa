## What happens
A survey by service ("armor merchant", "repair service", "trainer â€¦") lists merchants where the game data places them and never says that one is dead or gone. The survey by name does say so.

`batch1_good_157` (incident 103): turn 640 listed Rasheda (Fire and Steel, Chorrol) first. Elara travelled there twice (turns 818â€“929 and 1322â€“1437), waited 18 and 15 hours at the locked shop, picked the lock, paid a fine and lost stolen goods. By the last save (`batch1_good_157_t03526`) Rasheda is dead. In the same save three more providers are gone (Trevaia, Uravasa Othrelas, Marz of the Anvil chapel).

## Cause
1. `World.service_locations` / `provider_rows` / `smiths` do not ask the save about the person; only `search` does.
2. A plan step "travel Rasheda, then sell" goes on although the list by name says dead.

## Fix
One owner, the last save (`whereabouts`): the dead and the gone serve nobody, in every list of merchants. A step that wants to talk or trade with somebody dead fails at once and asks for a new plan; a visit to the body stays possible.
