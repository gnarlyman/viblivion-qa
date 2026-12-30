# A handle behind the drawbridge that it opens is offered as a move

**Class:** AI Play issue (harness), no game bug.

`batch1_good_150`, Fort Bulwark (cell `01000FD6`), t232 and t448: the list offered "Walk to Turn Handle, 74 m away, and use it: it opens the Gate" (`01001051`). It was taken twice, and each time the walk was refused at once: `shut_gate`, "The Drawbridge is shut across the only way there. Turn Handle 01001051 opens it, and that is on the other side". Incident 91.

The harness knows that before the walk (`levers.across`). `levers.row_note` tells what a handle opens and not that it lies behind it.
