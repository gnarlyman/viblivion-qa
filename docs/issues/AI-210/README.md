# AI-210 · Scrolling through different inventory pages triggered recovery

_Formerly H-404._

**Harness / QA Runner, build 135.** In `L5_terra_120`, decisions 14–16 moved from [books](books.png) to [keys](keys.png). The Scroll down button stayed at option 10 and the last menu text stayed “5”. The third page triggered a warning. After a tab change and two more scrolls the harness stopped at decision 20 and launched an unnecessary recovery.

Include ordered visible option labels in the repeat check for successful scrolls. Keep the page contents out of the recovery brief. Replaying all 21 decisions through `Progress.observe` no longer warns or stops. The regression test failed on distinct pages before the change. Cycling between the same two pages and retrying a failed scroll still stop.

A fresh continuation from `L5_terra_120_t00037`, `L5_terra_121`, scrolled four times at decisions 5–8, found the hammer and [repaired the shortsword](repair.png) at decision 13. Save `t00034` (`2a96e8a60236`) confirms Armorer 13 to 14, Endurance gains 7 to 8, 52 gold and unchanged 9/10 major gains. This is a projected +4. The character is still level 2.
