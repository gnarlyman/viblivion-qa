# AI-218 · Show when the tenth major skill gain can meet the remaining bonus

_Formerly H-412._

**Harness / QA Runner, build 135.** At `L5_terra_123_t01778` (`f45ef91fdfe3`) Terra had 9/10 major advances with Speed 14, Endurance 8 and Willpower 7. The observation gave the correct minimum of zero additional minor ranks. The first plan in `L5_terra_125` called for Alteration and the first search was specifically for that skill. Both are reasonable choices. Avoiding *every* major as premature misses an alternative.

Reopened `L5_terra_36_t01956` (`3d9290abfefe`) and `36_t02244` (`255ae68c1f18`). Restoration 26 to 27 was the sole rank change. Nine major advances became ten and the Willpower count of one became two on the queued level, with zero in the new row.

At nine majors with one rank missing across a three-attribute focus, report which uncapped major skills would close the gap and the projected offers if one advances next. Use the saved class, base attributes and counters. A possible gain does not change the plan or qualify a level.

The new test first failed for a missing forecast. With the change, replay of `123_t01778` shows Destruction or Restoration with +5 Speed, +4 Endurance and +4 Willpower. `122_t01277`, two Willpower ranks short, gives no such forecast. The synthetic controls also cover a different governing attribute, missing and capped ranks, a capped attribute, split gaps, an earlier level and readiness. The focused advancement, opportunities and focus tests passed.
