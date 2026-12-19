# AI-234 · Keep a repeated answer visible after leaving dialogue

_Formerly H-428._

**Harness / QA Runner, build 135.** In `L5_terra_132` Terra saw the [disposition option](../AI-233/README.md), selected Goodbye at decision 4 and looked up the exact power at 5. The lookup found one matching effect. The crosshair still indicated [Orok](orok.png), but his history showed just “topics offered”. Terra talked to him again at 7 without using the power. At 25–26 the crosshair still indicated [Chanel](chanel.png) but showed just “heard reply” after two identical answers.

While the same live contact is targeted, recall at most one repeated topic and reply. Match the contact reference and name, require a living nonhostile NPC and exclude schedule details. Also show an applicable known Charm option and its selected state when the spell list agrees with the selected ID. The reply itself can be benign. The framework makes no claim about its meaning or a required action. It never casts a spell on its own.

The original control lacked the repeated topic. Tests cover other contacts, a single answer, invalid hostility, death, changed journal state and incomplete spell lists. Replaying the continuation from `131_t00730` now gives Orok’s Gather Clues reply after the 36 → 50 gain at decisions 5–7, and Chanel’s own Gather Clues reply at 26. Both show the power unselected. This replay establishes the information, not a change in model decisions.
