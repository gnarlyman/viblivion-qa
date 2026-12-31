**AI Play Issue.** A long journey that begins with an enemy near is walked to its end; the map is never tried.

## Seen
`vanilla_new_good_008` (Brienne), from turn 409: a trip to Cheydinhal with `past_enemies`. The bandit gave up after seconds. The walk went on for about 90,000 units, 541 s of real time.

Measured over recent sessions of all six careers: 40 walks lasted over two minutes, 128 minutes together. 17 of them, 69 minutes, were ordered as `past_enemies` (`vanilla_new_knight_010` to Bravil 503 s, `batch1_knight_167` to Chorrol 309 s, and others). Not each one was checked for this cause.

## Cause
`preparation.by_map` said no as soon as a hostile was near at the start, so `preparation.ride` never began. `ride` already knows what to do then: `world_map.travel` refuses at once without opening the map, she walks first, and `trip.heed` ends the walk with `map_again` once she is away and nobody is after her.

## Fix
The clause is deleted. "Would the game refuse the map now?" has one owner, `foes.blockers`.
