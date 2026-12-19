# AI-185 · Compare spare goods and find possible buyers

_Formerly H-379._

**Harness / QA Runner · fixed locally.** In `L5_terra_101` the character went from 23 gold to 6. Eight searches for jobs in Bravil returned no listings. `L5_terra_105` decision 83 repeated that query from outside the city. Its empty response described possible skill practice even though no job had been found. The reference has incomplete coverage.

The new `consult trade` lists at most six held, unequipped stacks at a time by total base value. It supports a name, category or item ID search. Compare unit values, counts, weight, enchantment and script indicators. Exclude currency, picks, hammers, equipped goods and ambiguous or unrecognized stacks. For miscellaneous goods require a physical model and positive weight and reject attached scripts. Static facts alone do not establish ownership, restrictions, condition, willingness to buy or an actual price.

Use the [TES4 service flags](https://github.com/TES5Edit/TES5Edit/blob/dev-4.1.5/Core/wbDefinitionsTES4.pas#L2243-L2263) for weapon, armor, clothing and general merchandise leads. Survey indices and the selected route stay unchanged. Only verified living nonhostiles qualify as live matches. Unloaded people carry unknown life status. Suppress leads with a recent negative barter check. The driver still chooses where to go and what to keep or sell. Only an observed transfer proves an exchange. A missed job query now offers broader discovery without asserting anything about the region.

On the first observation in `L5_terra_107` the read-only query found a stack of two pelts at 10 each, a silver nugget at 15, and spare armor. It omitted the equipped raiment, shield and sword. In `L5_terra_108` from `L5_terra_105_t01910` (`da92236d9304`, seven gold), decision 15 requested trade and 16 surveyed a route to The Fair Deal. This separate branch lacked the pelts. No automatic search or price injection.

After [repairing the outside approach](../AI-188/README.md), `L5_terra_109` resumed `_108_t00081` (`0e1a03e23ccc`). It used the trade query, entered the shop and chose to sell three unequipped pieces to Nilawen. The [cuirass price](offer.png) was 33 against a base value of 85. Raw inventory shows exactly one cuirass removed at 22, one pair of boots at 24 and one pair of greaves at 26. Gold moved 7 → 40 → 49 → [65](sold.png). `t00097` (`64ff29f018db`) confirms 65 gold, Mercantile usage 0.8 to 2.0 and no new skill rank. The initial reference value was never credited as income.

`test_play_commerce.py`, `test_play_world.py` and `test_play_jobs.py` cover the layouts, excluded IDs, bounds, pagination, category matching, declined service, partial observations, active survey preservation, out-of-area searches and an omitted service flag. The new query and category and empty-search cases failed before implementation.
