# Nobody knows that a fish cannot leave the water

**Class:** AI Play issue (harness).

**Seen:** `vanilla_new_evil_097` and `_098` (Veyrala), two deaths in a row by a Rumare Slaughterfish in Lake Rumare ("Go Fish").

098, steps 48-50: full health (332), shielded, swimming. The duel with one Brood Mother cost 264 health for 27 % of hers and was broken off at 67. Then `retreat` ran along the paths in the water, `danger` after 44 frames ("It kept up with you ... Fight it here"), then `heal` in the water, dead.

**What was wrong:** the lost fight itself is fair. The way out is not: the foe swims and does not walk, which the game's own record of the creature says (flags of `CREA`). Dry ground is the one place where it cannot follow, and neither the choice of the fight's place nor `retreat` nor the hint asks for it. An escape by a door or "along the paths" is useless against a faster swimmer.

**Wanted:** one owner for the question "can this foe follow me there?", read from the game data; `retreat` uses it (nearest ground that she can climb and stand on), and a fight with such a foe is begun near the shore.

**How often:** 886 career sessions, 165 attacks on slaughterfish, 74 of them with a recorded exchange. All but one were fought swimming. 13 kills cost 22 health each; 39 ended `stuck` and 10 `unreachable`; the 11 that ran long (`hp_low`, `timeout`, `low_breath`) cost about 220 health each for about 115 of the fish's.

## Safety half: #527 (2027-01-01)
`retreat` from enemies that only swim now goes to the nearest dry ground out of their reach (`play/shallows.py`). Lab `lab_fish5`: ashore in 17 steps, 332 to 303 health, healed to full there.
Still open: the fight itself. The fish does not come to the standing place.
