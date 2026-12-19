# AI-230 · Keep a closed conversation topic visible after persuasion

_Formerly H-424._

**Harness / QA Runner, build 135.** In `L5_terra_130` Orgnolf answered Gather Clues by ending the conversation, including at decisions 85, 149 and 186. From `130_t01365`, `L5_terra_131` recalled the earlier refusal and [the Persuasion option](../AI-228/README.md) appeared at decision 7. After two other topics the model chose Persuasion and started [a free round at 41](start.png). [Disposition rose to 51](finish.png). The driver received `disposition_since_reply` only for the most recent topic, Stolen Painting. It repeated that topic verbatim, then tried Gather Clues. [Orgnolf still refused](reply.png).

After a verified improvement, prefer the latest outstanding topic that closed the conversation and show its previous answer. Otherwise keep the previous recency rule. A dialogue closing does not establish why, or how much disposition is needed. No dialogue choice or payment is automatic.

The intervening-topic control failed on the missing change. Replaying the recorded branch through decision 16 moved the 41 → 51 annotation from Stolen Painting to Gather Clues and preserved the refused reply. Tests retain the checks for other speakers, incomplete rounds and lowered disposition.

`131_t00129` (`476f7d7b21b5`) showed Speechcraft usage 4.8 → 7.2 since `130_t01365`. No new Speechcraft rank. Gold remained 23. This is evidence of a free practice opportunity. It does not establish success in getting testimony.
