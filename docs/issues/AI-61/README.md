# AI-61 · Saved player-made potions were unknown to inventory queries

_Formerly H-251._

**Harness / QA Runner. Fixed locally when loading a verified checkpoint.**

After brewing, `MG_brew_01` queried inventory for `FF000976` at turn 626. It saw one unknown alchemy item. The [inventory menu](inventory.png) showed Restore Health. The master file cannot identify this item because the game created it for the player.

On resume, the [catalog](../../../src/vibqa/play/magic.py) reads saved ALCH records and resolves effects against the same master as other consumables. It keeps IDs local to the loaded branch, leaves ambiguous names unresolved and excludes incomplete, deleted or unsupported records. A newly brewed potion may still need the in-game inventory menu for identification before the next reload.

* Replayed the turn 626 inventory query with the original static catalog and with verified save `MG_brew_01_t00630` (`c3ccc3d1fb`). Static lookup had no entry. The saved item had a single effect on self, Restore Health 1 for 5 seconds, consistent with the [craft preview](../AI-60/filled.png). Emergency advice still returned the two instant 35-point potions.
* The [branch isolation test](../../../tests/test_play_magic.py) assigns a poison to the same dynamic ID in a second save. It also covers a poison with the same name as a master-file remedy.
