# AI-100 · A viable focus hid cheaper opportunities

_Formerly H-294._

**Harness / QA Runner. Fixed locally.** At `L5_terra_20_t02649`, the saved focus of Endurance, Agility and Intelligence needed five more ranks each for +4. Four major advances remained. Speed had five credits and needed only three. Both plans were mathematically feasible, so the old advice never mentioned the opportunity. Terra independently chose Speed at decision 269 before the change.

[Plan comparison](../../../src/vibqa/play/advancement.py) can show one `closer_attribute` when a substitution saves two or more ranks without raising the minimum number of major or minor gains needed. It respects rank caps and saved class. It leaves the focus unchanged. [Tests](../../../tests/test_play_advancement.py) reject a one-rank improvement, exhausted attributes and a swap that would require additional majors. Applying it to `L5_terra_21_t02795` returned no recommendation.

Later, `L5_terra_28` chose Intelligence, Speed and Endurance. [Paid Block training](block.png) and `t00071` (`24e5bf903d23`) recorded Block 11 to 12, 145 to 35 gold and 6/10 major gains. At `t00547` the focus needed four, two and three ranks respectively. There is no evidence that the comparison caused that choice.
