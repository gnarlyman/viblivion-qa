# AI-102 · Nearby places to study were invisible across doors

_Formerly H-296._

**Harness / QA Runner. Fixed locally.** The local search could see loaded books. At `L5_terra_28_t00622` (`c31fbed06bf4`), only 35 gold remained and an Alchemy lesson was estimated at 90. Terra checked [the guild contact](contact.png), searched for Alchemy training and left without noticing a relevant book through one door.

The [world index](../../../src/vibqa/play/world.py) stores the skill and base for loose teaching books. [Search](../../../src/vibqa/play/vision.py) by subject and rank by estimated walk through connected spaces. Exclude disconnected placements such as the book warehouse, loaded references already evaluated, and previously opened titles on this branch. Static destinations are leads. They show no usable reference and cannot verify a lock, ownership, a successful route or an actual gain. The [opportunities query](../../../src/vibqa/play/opportunities.py) reports up to three subjects. In quiet play one nearby lead can be shown without a query. [Controls](../../../tests/test_play_opportunities.py) cover changed ownership warnings, opened copies, range, skill filters and the switch to a live reference. [World tests](../../../tests/test_play_world.py) include disconnected placements.

### Build 135 retry

In `L5_terra_31` from the same save, Terra checked the contact, requested `skill book Conjuration` at decision 3 and used the route through the library door. The game reported use of the guild key. Decision 8 activated the [targeted copy](target.png) `0015987B` with `crime_warning=false`. Decision 9 selected Exit on [the book screen](read.png). `t00104` (`3b6bb42c5d3d`) confirmed Conjuration 5 to 6 and Intelligence credit 4 to 5. Still 35 gold and six major advances. This is one development example, with no credit toward the independent validation set.
