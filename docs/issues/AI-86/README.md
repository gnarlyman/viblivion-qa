# AI-86 · A feasible level plan could depend on every remaining major gain

_Formerly H-279._

**Harness / QA Runner. Fixed locally.** A plan could be feasible on paper even though the next ordinary fight might make it impossible. The [forecast](../../../src/vibqa/play/advancement.py) now shows the minimum major ranks required by each selected attribute and the uncapped minor skills for remaining gaps. It highlights major skills at 90% or more throughout a level, dropping the threshold to 50% with three or fewer major gains left. The driver chooses the work. [Controls](../../../tests/test_play_advancement.py) distinguish a narrow plan from an impossible one and remove capped skills and earned bonuses from the options.

At `MG_brew_01_t00630`, choosing Strength, Endurance and Agility would require all six remaining major gains in Strength. Heavy Armor was at 99% toward another rank, so ordinary combat would put that focus at risk. At the earlier `MQ02_terra_04_t00193`, the same focus would require six of eight remaining major gains. These are lower bounds under the saved ranks and class. No assumption is made that the required work is available.

### Development failure on build 135

In `L5_terra_11` the later branch from `L5_terra_10_t00677` required at least 14 more minor ranks and had room for two major gains. Terra looked up opportunities and [gathered a useful ingredient](../AI-85/README.md), then pursued a journal in Fallen Rock Cave. Two skeletons presented an immediate threat. Terra used the [last healing potion](before.png) and the [next observation](after.png) confirmed 47.7 → 82.7 health and one fewer bottle. Checkpoint `L5_terra_11_t00860` (`7490b558eb`) recorded Heavy Armor 43 → 44, Destruction 25 → 26 and readiness for a level. No focused minor rank increased. The saved row for the completed interval contained 3, 2, 2, 3, 1, 4, 1, 0 in attribute order.

The character returned to Skingrad and slept at the Fighters Guild. [Frame 1291](menu.png) is dark during the fade. The raw level-up menu at decision 107 listed +2 for all seven non-Luck attributes. Terra gave up. No confirmed level 2 was saved. The observation changes are verified on archived data. The impact on level outcomes is still open.
