**Harness / QA issue (AI play).** The Bowels (`0003B59D`), a lava cave in the plane of "The Wayward Knight". Incident #321, `vanilla_new_good_031` (Brienne, neutral good). Ended with a death.

1. **The door was reached twice and not used.** `travel` and `go_to` to door `00026C41` ended with "arrived ... activate it now" (turns 758 and 998). It hangs over the lava, so she was swimming in front of it, unhurt. The safety rule "in lava: to a shore" came first each time and led her 500 to 800 units back. More than 25 `rejoin_path` followed.
2. **She went on jumping in the lava.** A jump onto a rock missed and she slid back into the lava (t2426). `climb` made its next try there with a run-up of 63 frames, the head under. The same thing happened again at t2489: 78 health, then dead.

**Fix**
- `lava.way_off`: whoever is afloat at the door that the walk just ended at opens it. With the head under, she comes up first. One owner for the safety tier of `rt_play` and for `onward`.
- `climb` and `footing` end their tries as soon as she swims.

**Lab `lab_lava1`** (build 407, node `vanilla_new_good_031_t00888`): `go_to 00026C41` arrived in the lava; `activate` led outside to `00039D6E` after 2 frames.
