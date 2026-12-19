# AI-220 · Read owned books in place without transferring them

_Formerly H-414._

**Harness / QA Runner, build 135.** A red warning on a book concerns taking it. Treating it as a prohibition on opening the book hid useful opportunities and excluded a valid skill gain from investigation.

Keep owned titles in study searches and recommendations. Respect the entrance, lock and container restrictions independently. At a book, show the driver that it can activate to read and choose Exit. Keep the engine's option numbers. Reject Take and direct activation in a read-only book menu before sending input. Only a matching live and displayed book reference, with both warnings explicitly clear at activation, can allow taking. Leaving the menu clears that permission.

Two disposable scripted checks used the earned Mystic Emporium save `L5_terra_35_t02281` (digest prefix `6b94ed90b42c`). Neither contributes campaign progress.

* `L5_read414_01` surveyed Mysticism and approached [The Black Arts On Trial](owned.png), live reference `00181D0B`, base `00024539`. The pick was red. [Reading](read.png) displayed the skill gain. Take remained option 0. Choosing Exit at option 1 [left the book on the counter](exit.png). Both complete live item lists matched.
* `L5_read414_saves` captured the approach (`t00009`) and the read (`t00013`). Mysticism rose from 5 to 6. Books Read and Skill Books Read each rose from 3 to 4. Inventory counts were identical. Items Stolen, Current Bounty and Largest Bounty remained zero. On this repetition the menu was already closed when the driver requested Exit. The harness rejected the stale option. This is evidence for the saved effect only. Discovery still requires an observed Exit for a replay candidate.

The previous behavior failed the owned-book controls. Regression tests also cover missing or contradictory evidence, transfer attempts, unchanged option indices, a clear pick, restricted entrances and read-only skill-book discovery. No Retail comparison or engine defect is claimed.
