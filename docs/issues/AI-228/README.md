# AI-228 · Show the cost and risk of persuasion when dialogue repeats

_Formerly H-422._

**Harness / QA Runner, build 135.** At decisions 103 and 115 Terra asked Chanel for evidence and [heard the same refusal](refusal.png). Orgnolf refused at 85 and 149, each time closing the conversation. The pilot had only 23 gold. Earlier menus listed Persuasion, but explained the free option only after opening it.

After a repeated answer or a reply that ended a conversation, preserve the actual response and identify a unique live Persuasion option. The explanation distinguishes inspecting disposition, a possible free round with downside and a paid bribe. It does not infer which answers are refusals or spend anything. A new quest notice or a completed change of disposition clears the cue, and hours alone do not trigger it.

The previous code failed both the repeated and closed-reply tests. In an offline replay the new option appeared at decisions 116–118 for Chanel. The steward's repeated visiting hours at 56 did not trigger it. Orgnolf had intervening journal changes, so the replay did not carry an old answer into his next conversation. No improved outcome is established by this check.
