# AI-611: Of five necromancers she went to none

**AI Play** · fixed · seen in `rt_life_12`, 822 to 940 s

Mazgra looked for "Necromancer" in Howling Cave. The search found five in the next room and two in another place. The harness goes on by itself only when one thing fits, so nothing followed. The search counted as a failed try, twice, and she walked back to the shrine without having met one.

**Fix:** when several people or creatures bear exactly the name she asks for, she goes to the nearest one that somebody saw and that is alive.

Test: `tests/test_play_onward.py` (`test_of_several_foes_with_one_name_the_nearest_that_was_seen_will_do`).
