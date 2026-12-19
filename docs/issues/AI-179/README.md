# AI-179 · Remember repeated answers across conversations

_Formerly H-373._

**Harness / QA Runner · fixed locally.** On build 135, `L5_terra_89` kept returning to Orgnolf for Gather Clues between decisions 419 and 464. `L5_terra_92` revisited Varon's Ardaline topic and `L5_terra_95` revisited Kurdan's Aleron topic. A single conversation's history could disappear each time the NPC dismissed the character.

Track a bounded 64 recent speaker and topic pairs in branch memory. Only count identical, witnessed, complete replies with the same closing behavior. Label a repeated answer on a unique matching topic. Clear on changed evidence or a quest notice. Leave all choices available, including later requests that involve a previously unhelpful contact.

The wheel distinguishes free persuasion from a separate bribe. Compare the [disabled offer](disabled.png), [free round capped with a 17 gold offer](capped.png) and [available round with a 10 gold offer](available.png). Quote the visible price and disposition bonus only when the control is enabled. The model still makes the decision.

From `L5_terra_95_t00579` the pilot in `L5_terra_98` spent 10 gold and still got refused. It left, spoke to another person, returned and played a free round. [Kurdan's exchange](kurdan.png) led to the [quest notice](update.png). Verified `0001F426` stage 20 at `t00042` (`9f9b0c98a597`) and 30 at `t00219` (`669ee2646c37`). Both saves had 147 gold. The character did not finish the quest. In a separate retest `L5_terra_99` still reopened the menu repeatedly, even after a 17 gold bribe changed disposition from 54 to 64. Feedback alone does not guarantee good decisions.

Tests in `test_play_curiosity.py` and `test_play_persuasion.py` exercise repeated conversations, changes of speaker or evidence and available versus disabled offers.
